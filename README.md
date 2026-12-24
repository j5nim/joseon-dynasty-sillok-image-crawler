# joseon-dynasty-sillok-image-crawler

조선왕조실록 원문 XML(공공데이터포털)에서 원본 이미지 주소를 뽑아서 국사편찬위원회 실록 사이트 이미지를 받는 코드.
XML이랑 이미지는 용량/저작권 문제로 안 올렸음.

> **English summary**
> Scripts to build an image list from the Annals of the Joseon Dynasty (조선왕조실록) source XML
> published on data.go.kr, and to download the matching original page scans from
> sillok.history.go.kr (National Institute of Korean History).
> `build_manifest.py` maps every article to its page image (131,085 pages from 673 XML files),
> and `download_images.py` fetches them politely (one request at a time, resumable).
> Covers 태조 (Taejo) to 철종 (Cheoljong). No XML or images are included in this repository.
> Python 3.8+, standard library only.

## 데이터

- 원문 XML: 공공데이터포털 `교육부 국사편찬위원회_조선왕조실록 정보_실록원문` (15053647), 20260821 버전 사용
  - 공공누리 1유형 (출처표시)
- 이미지: https://sillok.history.go.kr
  - 저작권은 국사편찬위원회에 있음. 받은 이미지 재배포 X, 대량으로 쓸 거면 국편에 먼저 문의하는 게 좋음

태조~철종까지만 있고 고종, 순종은 XML에 없음.

## XML 구조

zip 풀면 `2nd_w{코드}_{번호}.xml` 673개 + `history.dtd`

- 코드: 실록 종류 30개 (aa 태조 ~ ya 철종)
  - nb 선조수정, oa/ob 광해군 태백산본/정족산본, rb 현종개수, sb 숙종보궐정오, tb 경종수정
- 번호: 000 총서 / 1xx 재위 연도 / 200~ 부록
- level1 실록 > level2 년 > level3 월 > level4 일 > level5 기사

이미지 위치는 기사마다 `<source>` 안에 있음

```xml
<level5 id="waa_10107017_001">
  <front>
    <biblioData type="T">
      <title><mainTitle>태조가 백관의 추대를 받아 수창궁에서 왕위에 오르다</mainTitle></title>
      <source>
        <mainTitle type="태백산사고본">太祖實錄 1책 1권</mainTitle>
        <page begin="37장 A면"/>
      </source>
      <source>
        <mainTitle type="국편영인본">太祖實錄 1책</mainTitle>
        <page begin="19면"/>
      </source>
```

태백산사고본(광해군 정족산본은 정족산사고본)의 책/권/장/면으로 파일명을 만들고, 국편영인본은 안 씀.

XML에는 기사가 시작하는 면만 적혀 있어서 그 사이 면은 채워 넣고, 권 마지막 기사 뒤쪽 면은 다운받을 때 404 뜰 때까지 계속 받는 식으로 처리함.

## 이미지 주소

```
https://sillok.history.go.kr/images/org_images/{코드}/{파일명}
파일명: i{코드}_{글자}{권 3자리}{장 3자리}{a|b}00.jpg

iaa_d001037a00.jpg -> 태조실록 1권 37장 A면
```

글자는 보통 `d`인데 예외가 꽤 있음 (`build_manifest.py`의 `image_volume()` 참고)

- 광해군 태백산본(oa)은 장/면 말고 면 번호: `ioa_{권}{면}00.jpg` (1장A=001, 1장B=002)
- 세종실록 부록: 파일 번호 따라 idb / idc / idd / ide, 단종실록 부록: ifb
- 숙종실록, 보궐정오 중 한 권이 여러 책으로 나뉜 것: g / h / i
- 권 번호가 1부터 다시 시작하는 부록: s / x / y / l
- 선조실록 1책 1권 c, 27권 e

## 실행

python 3.8 이상, 외부 라이브러리 없음

```bash
unzip "교육부 국사편찬위원회_조선왕조실록 정보_실록원문_20260821.zip" '*.xml' -d xml

python3 build_manifest.py --xml-dir xml
# XML 673개, 이미지 131085면, 기사 381674건, 해석 실패 0건

# 며칠 걸려서 tmux 같은 데서 돌리는 거 추천
python3 download_images.py 2>&1 | tee -a download_log.txt
```

build_manifest.py

| 옵션 | 기본값 | |
|---|---|---|
| `--xml-dir` | 필수 | XML 폴더 (하위 폴더도 찾음) |
| `--out-dir` | `.` | csv 저장 위치 |

download_images.py

| 옵션 | 기본값 | |
|---|---|---|
| `--manifest` | `sillok_image_manifest.csv` | 이미지 목록 |
| `--out` | `sillok_images` | 저장 폴더, `{코드}/{파일명}`으로 저장됨 |
| `--failed` | `sillok_failed.csv` | 실패 기록 |
| `--delay` | `2` | 요청 간격(초) |
| `--pause` | `60` | 네트워크 에러 나면 쉬는 시간(초) |
| `--user-agent` | `joseon-dynasty-sillok-image-crawler` | |
| `--min-free-gb` | `50` | 디스크 남은 용량이 이거보다 적으면 멈춤 |

## 결과 파일

- `sillok_image_manifest.csv`: 실록, 코드, 책, 권, 장, 면, 파일명, URL, 근거(기사시작/사이채움), 시작기사수, 첫기사ID
- `sillok_articles.csv`: 기사ID, XML, 실록, 코드, 책, 권, 장, 면, 시작이미지
- `sillok_failed.csv`: 시각, 파일명, URL, 이유

예시 (앞부분만, URL은 생략)

`sillok_image_manifest.csv`

| 실록 | 코드 | 책 | 권 | 장 | 면 | 파일명 | 근거 | 시작기사수 | 첫기사ID |
|---|---|---|---|---|---|---|---|---|---|
| 태조실록 | aa | 1 | 1 | 1 | A | iaa_d001001a00.jpg | 기사시작 | 1 | waa_000001 |
| 태조실록 | aa | 1 | 1 | 2 | A | iaa_d001002a00.jpg | 기사시작 | 6 | waa_000003 |
| 태조실록 | aa | 1 | 1 | 8 | A | iaa_d001008a00.jpg | 사이채움 | 0 | |

`sillok_articles.csv`

| 기사ID | XML | 실록 | 코드 | 책 | 권 | 장 | 면 | 시작이미지 |
|---|---|---|---|---|---|---|---|---|
| waa_000001 | 2nd_waa_000.xml | 태조실록 | aa | 1 | 1 | 1 | A | iaa_d001001a00.jpg |
| waa_000003 | 2nd_waa_000.xml | 태조실록 | aa | 1 | 1 | 2 | A | iaa_d001002a00.jpg |

`sillok_failed.csv`

| 시각 | 파일명 | 이유 |
|---|---|---|
| 2026-12-18 19:25:44 | ica_d036001a00.jpg | RemoteDisconnected: Remote end closed connection without response |
| 2026-12-18 20:53:21 | ida_d035024a00.jpg | 404 |
| 2026-12-20 05:27:03 | ina_c001007a00.jpg | 건너뜀: 같은 권에서 404가 10번 연속 |

## 다운로드 관련 메모

- 한 번에 하나씩, 2초 간격으로 받음
- 이 사이트는 없는 이미지도 404가 아니라 200 + "요청하신 페이지를 찾을 수 없습니다" 페이지로 줌. 그래서 응답이 jpg가 아니면 이 문구로 404인지 확인함
- 같은 권에서 404가 10번 연속이면 그 권 나머지는 건너뜀
- 403/429, jpg 아닌 응답, 에러 5번 연속, 404 50번 연속, 디스크 부족이면 멈춤
- 다시 돌리면 이미 받은 건 건너뛰고 이어받음. 404랑 건너뛴 건 재시도 안 하고 네트워크 에러 난 것만 다시 시도함

## 받은 결과 (2026.12)

- Manifest 131,085면 중 130,957면 + 권 끝 면 2,559면 = 133,516장, 약 342GB
- 한 장에 2~3MB, 대략 2400×3700
- 못 받은 파일 128면
  - 선조실록 파일명 규칙이 일부 안 맞음 76면 (`ina_c001`, `ina_d026`) 
  - 원본에서 장 번호가 건너뛰어져 있는 곳 22면
  - 서버에 이미지 자체가 없음 9면 (세종실록 35권 24장 등)
  - 네트워크 에러 21면 (다시 돌리면 받아짐)
- 세조실록 악보(48, 49권 / `2nd_wga_200.xml`)는 국편영인본 정보만 있어서 목록에 안 들어감

## 라이선스

코드는 MIT. XML, 이미지 데이터는 포함하지 않음 (원 출처의 이용 조건을 따름)
