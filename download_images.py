import argparse
import csv
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request

# 이미지 없어도 404 안 주고 200 + 안내 페이지 줌 -> 문구로 걸러야 함
NOT_FOUND_TEXT = '요청하신 페이지를 찾을 수 없습니다'
FAILED_FIELDS = ['시각', '파일명', 'URL', '이유']
PERMANENT = ('404', '건너뜀')


def now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def abort(msg):
    sys.exit(f'\n[{now()}] 중단: {msg}\n같은 명령으로 다시 실행하면 이어서 받습니다.')


class Downloader:
    def __init__(self, args):
        self.out = args.out
        self.failed_path = args.failed
        self.delay = args.delay
        self.pause = args.pause
        self.user_agent = args.user_agent
        self.min_free = args.min_free_gb * 1e9
        self.failed = {}
        if os.path.exists(self.failed_path):
            with open(self.failed_path, encoding='utf-8-sig') as f:
                self.failed = {r['파일명']: r for r in csv.DictReader(f)}
        self.count = 0
        self.bytes = 0
        self.errors = 0      # 연속 에러 (네트워크, 5xx)
        self.not_found = 0   # 연속 404

    def save_failed(self):
        tmp = self.failed_path + '.part'
        with open(tmp, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, FAILED_FIELDS)
            w.writeheader()
            w.writerows(self.failed.values())
        os.replace(tmp, self.failed_path)

    def mark_failed(self, name, url, reason):
        self.failed[name] = {'시각': now(), '파일명': name, 'URL': url, '이유': reason}

    def request(self, url, path):
        req = urllib.request.Request(url, headers={'User-Agent': self.user_agent})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                ctype = r.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return '404'
            if e.code >= 500:
                return f'HTTP {e.code}'
            abort(f'서버가 요청을 거부했습니다 (HTTP {e.code}) {url}\n{e.read(300)!r}')
        except Exception as e:
            return f'{type(e).__name__}: {e}'

        if not data.startswith(b'\xff\xd8'):
            if NOT_FOUND_TEXT in data.decode('utf-8', 'replace'):
                return '404'
            abort(f'JPEG가 아닌 응답입니다 ({ctype}) {url}\n{data[:300]!r}')

        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.part', 'wb') as f:
            f.write(data)
        os.replace(path + '.part', path)
        return 'ok'

    def fetch(self, url, name, code, tail=False):
        path = os.path.join(self.out, code, name)
        if os.path.exists(path):
            return 'ok'
        prev = self.failed.get(name)
        if prev and prev['이유'].startswith(PERMANENT):
            return 'known'
        if shutil.disk_usage('.').free < self.min_free:
            abort('디스크 여유 공간이 부족합니다.')

        result = self.request(url, path)
        time.sleep(self.delay)

        if result == 'ok':
            self.count += 1
            self.bytes += os.path.getsize(path)
            self.errors = self.not_found = 0
            if self.failed.pop(name, None):
                self.save_failed()
            if self.count % 100 == 0:
                print(f'{now()} {self.count}장 {self.bytes / 1e9:.1f}GB 실패 {len(self.failed)}건 {name}', flush=True)
        elif result == '404':
            self.errors = 0
            if not tail:   # 권 끝 찾다가 난 404는 정상이라 기록 안 함
                self.mark_failed(name, url, result)
                self.save_failed()
                self.not_found += 1
                if self.not_found >= 50:
                    abort('404가 50번 연속 났습니다. 파일명 규칙이나 서버 상태를 확인하세요.')
        else:
            self.mark_failed(name, url, result)
            self.save_failed()
            self.errors += 1
            if self.errors >= 5:
                abort(f'오류가 5번 연속 났습니다. 마지막 오류: {result}')
            time.sleep(self.pause)
        return result


def next_page(name):
    m = re.fullmatch(r'(ioa_\d{3})(\d{3})00\.jpg', name)
    if m:
        return f'{m[1]}{int(m[2]) + 1:03d}00.jpg'
    m = re.fullmatch(r'(i[a-z]{2}_[a-z]\d{3})(\d{3})([ab])00\.jpg', name)
    if m[3] == 'a':
        return f'{m[1]}{m[2]}b00.jpg'
    return f'{m[1]}{int(m[2]) + 1:03d}a00.jpg'


def volume_of(name):
    return name[:7] if name.startswith('ioa_') else name[:8]


def download_volume(dl, rows):
    streak = 0
    result = None
    for i, row in enumerate(rows):
        result = dl.fetch(row['URL'], row['파일명'], row['코드'])
        streak = streak + 1 if result == '404' else 0
        if streak >= 10:   # 10번 연속 404면 이 권은 스킵
            for r in rows[i + 1:]:
                if not os.path.exists(os.path.join(dl.out, r['코드'], r['파일명'])):
                    dl.mark_failed(r['파일명'], r['URL'], '건너뜀: 같은 권에서 404가 10번 연속')
            dl.save_failed()
            return

    # xml엔 기사 시작면까지만 있어서 권 뒷부분은 404 날 때까지 계속 받아봄
    if result != 'ok':
        return
    last = rows[-1]
    name, base = last['파일명'], last['URL'].rsplit('/', 1)[0] + '/'
    while True:
        name = next_page(name)
        if dl.fetch(base + name, name, last['코드'], tail=True) != 'ok':
            break


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', default='sillok_image_manifest.csv')
    parser.add_argument('--out', default='sillok_images')
    parser.add_argument('--failed', default='sillok_failed.csv')
    parser.add_argument('--delay', type=float, default=2, help='요청 간격(초)')
    parser.add_argument('--pause', type=float, default=60, help='네트워크 오류 뒤 쉬는 시간(초)')
    parser.add_argument('--user-agent', default='joseon-dynasty-sillok-image-crawler')
    parser.add_argument('--min-free-gb', type=float, default=50)
    args = parser.parse_args()

    # 파일명 앞부분 같으면 같은 권
    volumes = {}
    with open(args.manifest, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            volumes.setdefault(volume_of(row['파일명']), []).append(row)

    dl = Downloader(args)
    for rows in volumes.values():
        download_volume(dl, rows)

    print(f'\n완료: 이번에 {dl.count}장({dl.bytes / 1e9:.1f}GB) 받음, 실패 {len(dl.failed)}건 -> {args.failed}')
