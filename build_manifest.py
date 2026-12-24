import argparse
import collections
import csv
import html
import pathlib
import re
import sys

IMAGE_BASE = 'https://sillok.history.go.kr/images/org_images/'

TITLES = {
    'aa': '태조실록', 'ba': '정종실록', 'ca': '태종실록', 'da': '세종실록', 'ea': '문종실록',
    'fa': '단종실록', 'ga': '세조실록', 'ha': '예종실록', 'ia': '성종실록', 'ja': '연산군일기',
    'ka': '중종실록', 'la': '인종실록', 'ma': '명종실록', 'na': '선조실록', 'nb': '선조수정실록',
    'oa': '광해군일기(태백산본)', 'ob': '광해군일기(정족산본)', 'pa': '인조실록', 'qa': '효종실록',
    'ra': '현종실록', 'rb': '현종개수실록', 'sa': '숙종실록', 'sb': '숙종실록보궐정오',
    'ta': '경종실록', 'tb': '경종수정실록', 'ua': '영조실록', 'va': '정조실록', 'wa': '순조실록',
    'xa': '헌종실록', 'ya': '철종실록',
}

# 숙종실록, 보궐정오는 한 권이 책 여러 개로 쪼개진 게 있음  (책,권) -> 글자
SPLIT_VOLUMES = {}
for vol, books in {13: (12, 13), 14: (14, 15), 15: (16, 17), 32: (34, 35),
                   34: (37, 38), 35: (39, 40, 41), 38: (44, 45), 50: (57, 58)}.items():
    letters = 'gi' if len(books) == 2 else 'ghi'
    for book, letter in zip(books, letters):
        SPLIT_VOLUMES[book, vol] = letter

# 부록은 권 번호가 1부터 다시 시작해서 글자로 구분  (코드,책) -> 글자
APPENDIX = {
    ('ma', 21): 's', ('na', 116): 's', ('pa', 50): 's', ('qa', 21): 's', ('qa', 22): 'x',
    ('ra', 23): 'l', ('rb', 29): 'l', ('va', 55): 'x', ('va', 56): 'y', ('wa', 35): 'x',
    ('wa', 36): 'y', ('xa', 9): 'x', ('ya', 9): 'y',
}

SOURCE_RE = re.compile(
    r'<level\d id="([^"]+)"'
    r'|<source>\s*<mainTitle type="([^"]*)">([^<]*)</mainTitle>\s*<page begin="([^"]*)"/>')


def image_volume(code, part, book, vol):
    # part = xml 파일명 끝 3자리  ex) 2nd_wda_200.xml -> '200'
    prefix, letter = 'i' + code, 'd'
    if code == 'da':
        prefix = {'200': 'idb', '300': 'idc', '400': 'idd', '500': 'ide', '600': 'ide'}.get(part, 'ida')
        if part == '600':
            letter = 's'
    elif code == 'fa' and part == '200':
        prefix = 'ifb'
    elif code in ('sa', 'sb'):
        letter = SPLIT_VOLUMES.get((book, vol), 'd')
    elif code == 'nb' and part == '200':
        letter = 'x'
    elif code == 'ka' and part == '200':
        letter = 's'
    elif code == 'na' and (book, vol) == (1, 1):
        letter = 'c'
    elif code == 'na' and vol == 27:
        letter = 'e'
    if vol == 1:
        letter = APPENDIX.get((code, book), letter)
    return code, prefix, letter, vol


def image_name(volume, leaf, side):
    code, prefix, letter, vol = volume
    if code == 'oa':
        # 광해군 태백산본만 면 번호로 되어있음 (1장A=001, 1장B=002 ...)
        return f'ioa_{vol:03d}{2 * leaf - (side == "a"):03d}00.jpg'
    return f'{prefix}_{letter}{vol:03d}{leaf:03d}{side}00.jpg'


def iter_sources(text):
    article = None
    for m in SOURCE_RE.finditer(text):
        if m[1]:
            article = m[1]
        else:
            yield article, m[2], html.unescape(m[3]).strip(), m[4]


def write_manifest(volumes, path):
    count = 0
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['실록', '코드', '책', '권', '장', '면', '파일명', 'URL', '근거', '시작기사수', '첫기사ID'])
        for key, (books, pages) in volumes.items():
            code, vol = key[0], key[3]
            book = books.most_common(1)[0][0]
            last = max(pages)
            # 기사 시작면 사이 빈 면도 채움 (마지막 기사 시작면까지만)
            for leaf in range(1, last[0] + 1):
                for side in 'ab':
                    if (leaf, side) > last:
                        break
                    ids = pages.get((leaf, side), [])
                    name = image_name(key, leaf, side)
                    w.writerow([TITLES[code], code, book, vol, leaf, side.upper(), name, IMAGE_BASE + code + '/' + name,
                                '기사시작' if ids else '사이채움', len(ids), ids[0] if ids else ''])
                    count += 1
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--xml-dir', required=True)
    parser.add_argument('--out-dir', default='.')
    args = parser.parse_args()

    files = sorted(pathlib.Path(args.xml_dir).rglob('2nd_w*.xml'), key=lambda p: p.name)
    if not files:
        sys.exit('2nd_w*.xml 파일이 없습니다.')
    if len(files) != 673:
        print(f'XML 파일이 {len(files)}개입니다. (20260821판은 673개)')

    volumes = {}   # (코드,접두어,글자,권) : (책번호 카운트, {(장,면): [기사id]})
    articles, unparsed = [], []
    for path in files:
        code, part = path.name[5:7], path.name[8:11]
        for article, kind, title, page in iter_sources(path.read_text(encoding='utf-8')):
            if '국편' in kind:   # 국편영인본은 이미지 주소랑 상관없음
                continue
            t = re.search(r'(\d+)책 ?(\d+)권', title)
            p = re.fullmatch(r'\s*(\d+)장 ?([ABab])면\s*', page)
            if not (t and p):
                unparsed.append((article, title, page))
                continue
            book, vol, leaf, side = int(t[1]), int(t[2]), int(p[1]), p[2].lower()
            key = image_volume(code, part, book, vol)
            books, pages = volumes.setdefault(key, (collections.Counter(), {}))
            books[book] += 1
            pages.setdefault((leaf, side), []).append(article)
            articles.append([article, path.name, TITLES[code], code, book, vol, leaf, side.upper(),
                             image_name(key, leaf, side)])

    out = pathlib.Path(args.out_dir)
    n_images = write_manifest(volumes, out / 'sillok_image_manifest.csv')
    with open(out / 'sillok_articles.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['기사ID', 'XML', '실록', '코드', '책', '권', '장', '면', '시작이미지'])
        w.writerows(articles)

    print(f'XML {len(files)}개, 이미지 {n_images}면, 기사 {len(articles)}건, 해석 실패 {len(unparsed)}건')
