# GlassDeck

[English](README.md) · [Tiếng Việt](README.vi.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · **한국어**

**Linux Mint(Cinnamon, X11)** 용 macOS 스타일 제어 센터입니다. Python + GTK3로 작성되었으며, 실행에 root 권한이 필요 없습니다.

<p align="center">
  <img src="docs/images/panel-main.png" width="280" alt="GlassDeck panel">
  <img src="docs/images/color-filters.gif" width="520" alt="Color Filters: choosing Red–Green correction">
</p>

## 설치

[최신 릴리스](https://github.com/papersciencemind-maker/glassdeck/releases/latest)에서 `.deb` 파일을 내려받아 설치합니다.

```bash
sudo apt install ./glassdeck_1.31.1_all.deb
```

그런 다음 마우스 포인터를 화면 오른쪽 위 모서리로 옮기거나, 패널의 GlassDeck 아이콘을 클릭하면 열립니다.

## 1. macOS 제어 센터와의 비교

macOS Ventura / Sonoma / Sequoia를 기준으로 한 비교입니다.

| macOS | GlassDeck |
|---|---|
| 메뉴 막대 오른쪽 아이콘으로 열고, 패널이 **오른쪽 위**에 나타남 | 포인터를 오른쪽 위 모서리로 옮기면 **바로 열립니다**(핫 코너). 패널 아이콘을 클릭하거나 `glassdeck --toggle`을 실행해도 됩니다 |
| 둥근 모서리 패널, "Vibrancy" 재질 | **Solid** 재질(Transparent는 보류 중, `experimental/` 참고) |
| 둥근 모듈을 4열 격자로 배치 | 같은 배치 |
| 연결 타일: Wi‑Fi, Bluetooth, AirDrop. 아이콘으로 켜고 끄고, 이름을 눌러 상세 목록 | Wi‑Fi, Bluetooth, **비행기 모드**(Linux에는 AirDrop이 없습니다). 이름을 클릭하면 네트워크/기기 목록이 열립니다 |
| 집중 모드(방해 금지), 스테이지 매니저, 화면 미러링 | Focus(Cinnamon 알림 끄기), **다크 모드**, **Night Light(야간 모드)** |
| 아이콘이 들어간 두꺼운 "디스플레이"·"사운드" 슬라이더 | 같습니다. **마이크** 슬라이더가 추가됩니다. 아이콘으로 음소거, `›`로 출력/입력 장치 선택 |
| Wi‑Fi 페이지에 VPN과 유선 네트워크도 표시 | Wi‑Fi 페이지에 **Ethernet**과 **VPN**(켜기/끄기)이 있으며, 있을 때만 표시됩니다. VPN 연결 중에는 Wi‑Fi 줄에 "· VPN"이 붙습니다 |
| 앱별 음량 | 사운드 페이지(`›`)의 **Applications**: 소리를 내는 앱마다 음량 슬라이더가 있고, 아이콘을 누르면 그 앱만 음소거 |
| Bluetooth 모듈에서 주변 기기 연결 | Bluetooth 페이지의 **Scan for Devices**를 누르면 주변 기기가 *Other Devices*에 나타납니다(30초 후 자동 중지). 클릭하면 페어링 후 연결되며, PIN 입력 창은 blueman이 띄웁니다 |
| AirPods / Bluetooth 기기 배터리 | BlueZ에서 읽은 기기 배터리를 Bluetooth 줄과 기기 목록에 표시 |
| "제어 항목 편집": 표시할 모듈과 순서 선택 | **Edit Controls…**: 타일별 표시/숨김, 모듈 순서 변경 |
| 전체 화면 동영상·게임 중에는 핫 코너가 반응하지 않음 | 같습니다(설정에서 끌 수 있음) |
| 지금 재생 중: 앨범 아트, 제목, 재생 버튼 | MPRIS로 읽습니다(Spotify, Chrome, Brave, Firefox, VLC, Rhythmbox 등). 클릭하면 재생 중인 앱으로 이동. 그 앱만의 볼륨 슬라이더가 있고, **×**를 누르면 다시 재생될 때까지 숨겨집니다 |
| 손쉬운 사용: 색상 필터(회색조, 색각 보정) | **Color Filters** 타일: 글쓰기와 읽기를 위한 종이 같은 흑백 화면, 또는 적록·청황 색각 이상을 위한 색 보정. [Color Filters](#color-filters) 참고 |
| 화면 미러링, 외부 디스플레이 | **Displays** 타일(또는 Display 옆의 ›): *Laptop Screen Only*, *Duplicate*, *Extend*, *Second Screen Only*. [Displays](#displays) 참고 |
| 기타 모듈: 키보드 밝기, 배터리 등 | 키보드 백라이트, Keep Awake(잠자기 방지), 스크린샷, 화면 잠금, 배터리 잔량 |
| 바깥을 클릭하거나 Esc로 닫기, 페이드·슬라이드 애니메이션 | 같습니다 |

## 2. 모양

현재는 **Solid**만 있습니다. 불투명한 배경으로 가장 읽기 쉽습니다. 모양은 **라이트 / 다크 / 자동** 중에서 고를 수 있습니다. 자동은 GTK 테마를 따라 테마의 실제 밝기와 강조색을 쓰고, 테마를 바꾸면 바로 반영됩니다(직접 고른 강조색은 유지).

**Transparent**는 Cinnamon이 아직 창 뒤쪽의 실시간 흐림 효과를 지원하지 않아 보류 중입니다. 코드는 남아 있으며 `GLASSDECK_EXPERIMENTAL=1`로 켤 수 있습니다. [experimental/README.md](experimental/README.md)(영어)를 참고하세요.

## 3. 설치 방법

릴리스의 `.deb`(시스템 전체 설치)는 위의 "설치"를 참고하세요. `.deb`를 직접 빌드하려면:

```bash
./packaging/build-deb.sh                      # dist/glassdeck_<version>_all.deb 생성
sudo apt install ./dist/glassdeck_1.31.1_all.deb
```

패키지는 `/usr/lib/glassdeck`에 설치되고 `/usr/bin/glassdeck` 명령을 제공하며, `/etc/xdg/autostart`를 통해 로그인할 때 실행됩니다. 제거는 `sudo apt remove glassdeck`. 색상 필터가 켜져 있다면 먼저 끄세요(또는 *시스템 설정 › 확장* 에서 *GlassDeck Color Filters* 를 끄세요). 그렇지 않으면 필터가 그대로 남습니다.

**업데이트:** 직접 설치한 `.deb`는 업데이트 관리자가 알지 못하므로, GlassDeck가 하루에 한 번 GitHub를 확인합니다. 새 버전이 나오면 패널 맨 아래에 **Update available** 막대가 나타납니다. 누르면 GlassDeck가 새 `.deb`를 내려받아 확인하고(GitHub의 SHA-256, 패키지 이름과 버전), 비밀번호를 물은 뒤 설치하고 새 버전으로 다시 시작합니다. **×**를 누르면 다음 버전까지 막대를 숨깁니다. *Edit GlassDeck… › Updates*에 **Check Now** 버튼과 매일 확인을 끄는 스위치가 있습니다. 확인할 때 개인 정보는 보내지 않지만 GitHub에는 IP 주소가 보입니다. (1.11 이전 버전은 확인하지 않으므로 한 번은 직접 업데이트해 주세요.)

패키지 없이 내 사용자 계정에만 설치할 수도 있습니다.

```bash
./install.sh
```

GlassDeck를 `~/.local/share/glassdeck`에 복사하고, `~/.local/bin/glassdeck`를 만들고, 앱 메뉴에 추가한 뒤, **로그인 시 실행**을 켜고 바로 실행합니다. 로그인 시 실행을 원하지 않으면 `./install.sh --no-autostart`. 제거는 `./uninstall.sh`(`--purge`를 붙이면 설정도 삭제).

필요한 라이브러리(Linux Mint에 기본 설치됨): `python3-gi`, `gir1.2-gtk-3.0`, `python3-gi-cairo`, `gir1.2-xapp-1.0`, `python3-xlib`. 사용하는 시스템 도구: `nmcli`, `bluetoothctl`, `rfkill`, `pactl`, `gnome-screenshot`. 도구가 없으면 해당 컨트롤은 숨겨집니다.

> ⚠️ **핫 코너 충돌:** Cinnamon이 오른쪽 위 모서리에 동작(예: Scale)을 지정해 두었다면 GlassDeck보다 먼저 실행됩니다. **Edit GlassDeck…**(전용 버튼 있음) 또는 *시스템 설정 › 핫 코너*에서 끄세요.

## 4. 사용법

패널을 여는 방법:

- 포인터를 오른쪽 위 모서리에 대면 바로 열립니다. 실수로 열리는 것을 막으려면 Edit GlassDeck…에서 *Hold*를 선택하세요. 포인터를 N초 동안 두어야 열립니다(작은 진행 링이 표시됨).
- Cinnamon 패널의 GlassDeck 아이콘을 클릭합니다.
- `glassdeck --toggle`을 실행합니다. *키보드 › 단축키 › 사용자 지정*에서 키에 지정할 수 있습니다.

기타 명령:

```
glassdeck                    백그라운드 실행(데몬)
glassdeck --toggle | --show | --hide
glassdeck --grayscale          색상 필터 켜기/끄기
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte
glassdeck --trigger hotcorner|dwell|off   (hotcorner = 바로 열기)
glassdeck --quit
```

설정은 패널의 **Edit GlassDeck…**에 있습니다.

- 재질, 모양
- 모서리 동작(*Instant* = 바로 열기, *Hold* = N초 머무르기, *Off* = 끄기)
- 머무르는 시간
- 패널 아이콘 표시/숨김
- 로그인 시 실행
- 전체 화면 앱 사용 중에는 모서리 무시
- **Edit Controls…**: 각 타일(Airplane Mode, Focus, Dark Mode, Night Light, Keyboard Brightness, Keep Awake, Color Filters, Displays, Screenshot, Lock Screen, Battery) 표시/숨김과 모듈(Display, Sound, Microphone, Now Playing, Quick actions) 순서 변경. 초기화 버튼 포함.

패널이 열려 있는 동안에는 시스템 이벤트에 따라 모든 것이 바로 갱신됩니다. 음량 키, 헤드폰 연결, Bluetooth 연결, 곡 변경 등. 주기적으로 확인(폴링)하지 않습니다. 패널을 닫으면 감시 프로세스(`pactl subscribe`, `nmcli monitor`, `rfkill event`)도 멈춥니다. 패널이 열려 있어도 볼륨, 음소거, 마이크 음소거, 밝기 키(Fn+F 키나 볼륨 노브)가 동작하며, 누르는 즉시 슬라이더가 움직입니다.

### 키보드 단축키

*Edit GlassDeck… › Keyboard Shortcuts…* 에서 패널 열기/닫기, Displays 페이지, 색상 필터 켜기/끄기, 각 필터(회색조와 색각 보정 3가지), Night Light, Dark Mode, Focus, Keep Awake에 단축키를 지정할 수 있습니다. 항목을 누르고 키 조합(Ctrl, Alt 또는 Super 포함)을 누르세요. Backspace로 삭제합니다. **Use suggested shortcuts** 는 비어 있는 항목에 추천 키를 채우고, 이미 쓰이는 키는 건너뜁니다. 직접 선택하기 전에는 아무것도 지정되지 않습니다. Cinnamon의 일반 사용자 단축키라서 패널이 닫혀 있어도 동작합니다. 스크린샷 키(Print 등, Cinnamon 설정)도 같은 페이지에 표시됩니다.

터미널에서도 실행할 수 있습니다: `glassdeck --filter grayscale|deutan|protan|tritan|crt`, `glassdeck --do dark|night|focus|awake`, `glassdeck --page display`.

**편집기가 있는 스크린샷.** 스크린샷 타일을 누르면(또는 `glassdeck --snip`, 단축키 설정에서 *편집기가 있는 스크린샷*에 지정한 키. 시스템 캡처 단축키는 그대로입니다) 화면이 바로 멈춥니다. 사각형을 드래그한 뒤 반투명 유리 도구 막대로 그릴 수 있습니다: 직선, 화살표, 사각형, 채운 상자, 타원, 채운 타원, 펜, 형광펜(**브러시** 또는 **도형**), 텍스트, 단계 번호, 모자이크. 그리는 동안 **Ctrl**을 누르면 정사각형·정원, 직선과 화살표는 수평·수직·45°가 됩니다. *선 스타일*로 선, 화살표, 테두리, 펜을 실선, 파선, 점선, 일점쇄선 또는 하트·꽃·별 모양으로 그릴 수 있습니다. 선택 영역 옆 카드에는 기본 18색, 전체 색상 선택기, **불투명도**와 **크기** 슬라이더(마우스 휠로도 크기 조절), **레이어** 스위치, **둥근 모서리** 스위치(저장·복사·고정한 스크린샷에 스쿼클 모서리 적용, 기본은 직각), 레이어 목록이 있습니다. 레이어를 켜면 모든 도형이 따로 유지되어 목록에서 숨기기·삭제·선택·순서 변경이 가능하고, **Ctrl을 누른 채 드래그**해 도형을 이동하거나 *도형 편집*으로 스타일을 바꿀 수 있습니다. 끄면 Flameshot처럼 이미지에 바로 그립니다. Enter 복사, Ctrl+S 사진 폴더에 저장, 핀 버튼으로 화면에 고정, Ctrl+Z / Ctrl+Shift+Z 실행 취소·다시 실행, Ctrl+A 전체 화면 선택, Space 또는 오른쪽 클릭으로 패널 숨김, F1로 화면 도움말 전환, Esc 취소. 그리는 동안 도구 막대가 비켜나며, 선택 영역이 너무 크면 옆 카드가 화면 가장자리에 붙습니다. 타일을 오른쪽 클릭하면 전체 화면 / 창 / 영역을 고를 수 있습니다. 설정의 *Area screenshots open the editor*를 끄면 일반 영역 캡처로 돌아갑니다.

**창 캡처.** 캡처 화면에서 **Alt**를 누른 채 창을 클릭하면 해당 창이 선택됩니다(다른 창에 가려진 부분까지 그 창 자체를 캡처합니다).

**편집기.** *편집기에서 열기*(캡처 화면의 옆 카드 또는 고정 이미지 메뉴)로 별도 창에서 열며 레이어는 계속 편집할 수 있습니다. 배경(화려한 추상, 검정, 회색, 흰색, 사용자 색, 없음, 선택한 폴더의 내 이미지)을 넣고 여백과 둥근 모서리를 조절하고 제목과 설명을 추가한 뒤 복사, 저장, 다른 이름으로 저장, 고정할 수 있습니다. Ctrl을 누르면 도형에 이동 아이콘이 나타나고, 선택한 도형은 손잡이로 크기를 바꿀 수 있습니다. 고정 이미지에는 오른쪽 클릭 메뉴가 있습니다.

### Color Filters

휴대폰의 *손쉬운 사용 › 색상 필터* 와 같습니다. **Color Filters** 타일을 **클릭**하면 필터를 켜고 끄고, **오른쪽 클릭**하면 필터 종류와 강도를 고를 수 있습니다.

- **Grayscale**: 흑백.
- **Red–Green**(적록): 두 가지, *Deuteranomaly*(녹색약, 가장 흔함)와 *Protanomaly*(적색약).
- **Blue–Yellow**(청황): *Tritanomaly*(청색약).
- **CRT monitor**(CRT 모니터): 주사선, 형광체 줄무늬, 어두워지는 모서리로 옛날 화면을 재현합니다. 레트로 게임용이며 전체 화면 게임에도 적용됩니다. [9가지 중에서 고를 수 있습니다](#crt-모니터).

<img src="docs/images/panel-filters.png" width="300" alt="The Color Filters page">

#### Grayscale

<img src="docs/images/grayscale.gif" width="640" alt="Turning on Grayscale from the panel">

Grayscale은 화면 전체를 흑백으로 바꿉니다. 눈길을 끄는 것은 색입니다. 빨간 알림 배지, 화려한 아이콘, 알록달록한 썸네일. 색을 빼면 화면이 조용해지고 글자가 앞으로 나옵니다.

- **글쓰기:** 종이처럼 소박한 화면이라 주의를 빼앗는 것이 줄어듭니다.
- **문서와 PDF 읽기:** 종이책이나 전자잉크 단말기로 읽는 느낌에 가깝고, 오래 읽어도 눈이 덜 피로합니다.
- **밤에 쉬기:** Night Light와 함께 쓰면 더 부드럽고 자극이 적은 화면이 됩니다.
- **디자인 확인:** 색이 없어도 글자와 도형이 잘 보이는지(대비 / 명암) 한눈에 확인할 수 있습니다.

#### CRT 모니터

옛날 게임은 그 시절의 화면에 맞춰 그려졌습니다. 이 필터는 창 모드든 전체 화면이든 게임이나 에뮬레이터 위에 그 화면을 되살립니다.

<img src="docs/images/crt-before-after.jpg" width="830" alt="같은 폭포를 선명한 픽셀과 CRT 필터로 비교: 줄무늬가 투명한 물로 바뀜">

**게임기와 TV**는 TV 영상 케이블처럼 게임 픽셀 약 두 개만큼 옆으로 번지게 합니다. 많은 옛날 게임은 폭포나 그림자를 한 열씩 걸러 그리고 이 번짐에 기댔습니다. 요즘 화면에서는 줄무늬로 보이지만, 여기서는 다시 물 너머가 비쳐 보입니다.

<img src="docs/images/panel-crt.png" width="260" align="right" alt="색상 필터 페이지의 CRT 부분">

**게임 픽셀 크기**는 게임과 맞아야 합니다. 전체 화면 콘솔 게임은 대부분 '자동'이 맞고, 창 모드에서는 줄무늬가 사라질 때까지 슬라이더를 움직이세요.

다른 종류:

- **표준**: 주사선과 형광체 줄무늬, 약간의 번짐
- **아케이드 게임기**: 깊은 주사선과 선명한 색
- **가정용 TV**: 부드럽고 색이 살짝 번짐
- **낡은 TV**: 바랜 색, 잔상, 어두운 모서리
- **PC 모니터**: 가장 섬세하고 읽기 쉬움
- **흑백 TV**, **녹색 터미널**, **호박색 터미널**: 단색

터미널에서는 `glassdeck --crt blend`(또는 `classic`, `arcade`, `tv`, `worn`, `pc`, `bw`, `green`, `amber`)로 켜고, `glassdeck --filter crt`로 켜거나 끕니다.

<br clear="right">

<img src="docs/images/crt-kinds.jpg" width="830" alt="9가지 CRT">

<img src="docs/images/crt-scenes.jpg" width="830" alt="9가지 CRT">

*장면은 설명을 위해 그린 것이며 실제 게임이 아닙니다. 에뮬레이터의 CRT 또는 스무딩 필터는 효과가 겹치지 않도록 꺼 주세요.*

#### 색각 보정

남성 약 12명 중 1명, 여성 약 200명 중 1명은 일부 색을 비슷하게 봅니다. 주로 빨강과 초록, 드물게 파랑과 노랑입니다. 보정 필터는 이런 색들을 서로 떨어뜨려 차트, 지도, 상태 표시등, 색으로 구분된 코드, 게임에서 더 쉽게 구별하게 해 줍니다. 자신의 눈에 맞는 종류를 고르고, 헷갈리던 색이 확실히 다르게 보일 때까지 강도를 조절하세요.

![Before and after: a red–green chart as seen with red–green color blindness, without and with the filter](docs/images/colorblind-before-after.png)

정상 색각을 되돌려 주지는 않으며, 다른 색도 조금 달라집니다. 새 기능이라 색각 이상이 있는 분들의 의견을 특히 환영합니다([피드백 환영](#8-피드백-환영) 참고).

필터는 끌 때까지 켜진 상태가 유지되며, 다시 로그인해도 그대로입니다. `glassdeck --grayscale`로 선택한 필터를 켜고 끌 수 있으니 *키보드 › 단축키 › 사용자 지정*에서 키를 지정해 두세요.

효과는 Cinnamon 컴포지터가 그립니다(처음 사용할 때 GlassDeck가 작은 Cinnamon 확장을 설치하고 켭니다). 색상 프로파일 / 캘리브레이션과 Night Light는 건드리지 않습니다. 마우스 포인터에는 필터가 적용되지 않으며, 일부 전체 화면 게임이나 동영상도 필터 없이 보일 수 있습니다.

설정은 `~/.config/glassdeck/config.json`에 저장되며, `corner_size`, `accent`, `show_dwell_indicator`도 들어 있습니다.

리소스 사용량: 메모리 약 60–75 MB, 유휴 시 CPU는 거의 0%.

### Displays

외부 모니터나 프로젝터를 연결할 때 씁니다(Windows의 Win+P와 같음). **Displays** 타일(또는 *Display* 옆의 **›**)을 누르고 고르세요.

- **Laptop Screen Only**: 다른 화면을 끕니다.
- **Duplicate**: 모든 화면에 같은 내용을, 모두 지원하는 가장 큰 해상도로 보여 줍니다. 발표할 때 좋습니다.
- **Extend**: 다른 화면을 노트북 화면 오른쪽으로 이어지는 데스크톱으로 씁니다.
- **Second Screen Only**: 노트북 화면을 끕니다.

그러면 Cinnamon이 *Keep these display settings?* 라고 묻습니다. 답하지 않으면 몇 초 뒤 자동으로 되돌아가므로, 화면이 안 나오는 프로젝터 때문에 갇히는 일은 없습니다. Cinnamon은 모니터마다 선택을 기억합니다. 위치나 해상도를 바꾸려면 페이지 아래의 **Display Settings…**를 쓰세요.

## 5. 브라우저 확장: 재생 중인 탭으로 이동

> **현재 숨겨져 있습니다.** 기본적으로 Now Playing을 클릭하면 브라우저 창만 앞으로 나옵니다. 아래 기능을 써 보려면 GlassDeck를 `GLASSDECK_EXPERIMENTAL=1`로 실행하세요.

Now Playing을 클릭하면 재생 중인 앱이 앞으로 나옵니다. 브라우저의 경우 **GlassDeck Media Bridge** 확장이 있으면 정확한 탭(예: 재생 중인 YouTube 탭)으로 전환할 수 있습니다. Chrome, Brave 등 Chromium 기반 브라우저에서 동작합니다.

**동작 방식:**

- GlassDeck가 `127.0.0.1:47819`에서 WebSocket 서버를 실행합니다.
- 확장이 이 서버에 연결합니다. 올바른 확장 ID가 아닌 연결은 거부되므로 웹 페이지는 접근할 수 없습니다.
- Now Playing을 클릭하면 GlassDeck가 곡 제목을 확장에 보내고, 확장이 그 탭을 찾아 전환한 뒤 GlassDeck가 브라우저 창을 앞으로 가져옵니다.
- 일반적인 "네이티브 메시징"을 쓸 수 없는 Flatpak 버전 Brave에서도, 네트워크 권한이 있으므로 동작합니다.

**확장 설치**(브라우저마다 한 번). GlassDeck가 확장을 `~/.local/share/glassdeck-browser-extension`에 복사합니다. 그다음:

1. `chrome://extensions`(또는 `brave://extensions`)를 엽니다.
2. **개발자 모드**를 켭니다.
3. **압축해제된 확장 프로그램을 로드합니다**를 클릭하고 그 폴더를 선택합니다. 파일 선택 창에서 `Ctrl+L`을 누르고 경로를 붙여 넣습니다.

**Flatpak 버전 Brave**는 먼저 그 폴더의 읽기 권한을 준 뒤 Brave를 다시 시작합니다.

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

연결 상태는 `glassdeck --extension` 또는 **Edit GlassDeck…**의 *Browser tab switching*에서 확인할 수 있습니다.

## 6. 패널의 Wi‑Fi, 사운드, Bluetooth 애플릿 대체

GlassDeck가 Wi‑Fi와 사운드 애플릿의 역할을 하므로, 이 두 애플릿은 Cinnamon 패널에서 제거해도 됩니다. 배터리 잔량을 늘 볼 수 있도록 배터리 애플릿은 남겨 두는 것이 편합니다.

Bluetooth는 **blueman을 제거하지 마세요.** 페어링 창(PIN)과 파일 수신을 담당합니다. 바로 종료하는 빈 스크립트 `~/.local/bin/blueman-tray`로 아이콘만 숨기면 됩니다. blueman의 트레이 아이콘만 대체하고 백그라운드 서비스는 계속 동작합니다(`PATH`에서 `~/.local/bin`이 맨 앞에 있어야 합니다).

제거하기 전에 나중에 되돌릴 수 있도록 패널 설정을 백업해 두세요(`gsettings get org.cinnamon enabled-applets`).

## 7. 코드 구조

```
bin/glassdeck          런처
glassdeck/app.py       Gtk.Application(단일 인스턴스), CLI, 핫 코너 감시, 트레이, caffeine, 자동 시작
glassdeck/panel.py     패널 창: cairo 그리기, Wi‑Fi/Bluetooth/Sound/Settings 페이지, 입력 잡기와 닫기
glassdeck/widgets.py   macOS 스타일 컨트롤(타일, 원형 버튼, 슬라이더, 세그먼트)
glassdeck/style.py     재질 × 모양별로 생성하는 CSS
glassdeck/live.py      이벤트 기반 실시간 갱신(pactl, nmcli, rfkill, D-Bus, gsettings)
glassdeck/backends.py  시스템 연동: nmcli, bluetoothctl, rfkill, pactl, gsettings, Cinnamon·UPower D-Bus, MPRIS
glassdeck/bridge.py    브라우저 확장용 WebSocket 서버
browser-extension/     "GlassDeck Media Bridge" 확장(Chrome/Brave, MV3)
experimental/          보류 중인 코드: Transparent, 스냅숏 흐림
```

**제한 사항:**

- X11에서만 동작합니다. Cinnamon은 기본적으로 X11을 사용하며, Wayland에서는 전체 화면 기준 포인터 위치를 읽을 수 없습니다.

## 8. 피드백 환영

**제작자가 테스트함, 더 많은 의견 환영.** 제작자의 컴퓨터에서는 잘 동작합니다. 다른 하드웨어에서의 보고가 큰 도움이 됩니다.

- Bluetooth 기기 연결 / 해제, *Other Devices*에서 새 기기 페어링
- 비밀번호가 있는 새 Wi‑Fi 네트워크 연결

**아직 테스트하지 않음.** 구현은 되어 있지만 실제 기기에서 시험해 보지 않았습니다.

- VPN과 Ethernet 연결 / 해제(Wi‑Fi 페이지)
- Bluetooth 기기 배터리(BlueZ `Battery1`)

**특히 필요: 색각 이상이 있는 분.** Red–Green 또는 Blue–Yellow 필터로 색을 구별하기 쉬워졌나요? 어떤 종류와 강도가 맞았나요?

무엇을 해 봤고 결과가 어땠는지 적어 [이슈를 등록](https://github.com/papersciencemind-maker/glassdeck/issues)해 주세요.

## 9. 라이선스

MIT — [LICENSE](LICENSE)를 참고하세요.
