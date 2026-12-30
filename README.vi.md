# GlassDeck

[English](README.md) · **Tiếng Việt** · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [한국어](README.ko.md)

Control Center kiểu macOS cho **Linux Mint (Cinnamon, X11)**. Viết bằng Python + GTK3, chạy không cần quyền root.

<p align="center">
  <img src="docs/images/panel-main.png" width="280" alt="GlassDeck panel">
  <img src="docs/images/color-filters.gif" width="520" alt="Color Filters: choosing Red–Green correction">
</p>

## Cài nhanh

Tải file `.deb` ở [bản phát hành mới nhất](https://github.com/papersciencemind-maker/glassdeck/releases/latest) rồi cài:

```bash
sudo apt install ./glassdeck_1.31.1_all.deb
```

Sau đó đưa chuột vào góc trên bên phải màn hình, hoặc bấm icon GlassDeck trên panel.

## 1. Control Center của macOS hoạt động thế nào

Tóm tắt từ macOS Ventura/Sonoma/Sequoia:

| macOS | GlassDeck |
|---|---|
| Mở từ icon ở góc phải menu bar, panel thả xuống ở **góc trên bên phải** | Đưa chuột vào góc trên phải là **mở ngay** (hot corner). Cũng có thể bấm icon trên panel hoặc chạy `glassdeck --toggle` |
| Panel bo góc, chất liệu "vibrancy" | Chất liệu **Đặc (Solid)** (Transparent đang tạm cất, xem `experimental/`) |
| Các ô bo tròn, xếp lưới 4 cột | Giữ đúng bố cục đó |
| Ô kết nối lớn: Wi‑Fi, Bluetooth, AirDrop. Bấm icon để bật/tắt, bấm chữ để mở danh sách | Wi‑Fi, Bluetooth, **Airplane Mode** (Linux không có AirDrop). Bấm vào chữ để mở danh sách mạng hoặc thiết bị |
| Focus (Không làm phiền), Stage Manager, Screen Mirroring | Focus (tắt thông báo Cinnamon), **Dark Mode**, **Night Light** |
| Thanh trượt Display và Sound dày, icon nằm trong thanh | Giống vậy, thêm thanh **Microphone**. Bấm icon để tắt tiếng, bấm `›` để chọn loa hoặc mic |
| Trang Wi‑Fi có thêm VPN và mạng dây | Trang Wi‑Fi có mục **Ethernet** và **VPN** (bật/tắt), chỉ hiện khi máy có. Dòng Wi‑Fi ghi thêm "· VPN" khi VPN đang bật |
| Âm lượng riêng từng app | Trang Sound (`›`) có mục **Applications**: thanh âm lượng riêng cho từng app đang phát, bấm icon để tắt tiếng app đó |
| Module Bluetooth liệt kê thiết bị ở gần để kết nối | Nút **Scan for Devices** trong trang Bluetooth liệt kê thiết bị ở gần trong mục *Other Devices* (tự dừng sau 30 giây). Bấm vào để ghép đôi và kết nối; hộp nhập PIN do blueman hiện |
| % pin của AirPods / thiết bị Bluetooth | % pin thiết bị Bluetooth đọc từ BlueZ, hiện ở dòng Bluetooth và trong danh sách thiết bị |
| "Edit Controls": chọn module nào hiện và thứ tự | **Edit Controls…**: ẩn/hiện từng ô, đổi thứ tự các module |
| Hot corner không bật khi đang xem video/chơi game toàn màn hình | Giống vậy (tắt được trong cài đặt) |
| Now Playing: ảnh bìa, tên bài, nút phát nhạc | Đọc qua MPRIS (Spotify, Chrome, Brave, Firefox, VLC, Rhythmbox…). Bấm vào để nhảy tới app đang phát. Có thanh kéo âm lượng riêng cho app đó, và nút **×** ẩn ô này cho tới khi có nhạc phát lại |
| Phím tắt trợ năng: Bộ lọc màu (Grayscale, chỉnh màu cho người mù màu) | Ô **Color Filters**: màn hình đen trắng như trang giấy để viết và đọc, hoặc chỉnh màu cho người mù màu đỏ–lục và lam–vàng. Xem [Color Filters](#color-filters) |
| Nhân đôi màn hình, màn hình ngoài | Ô **Displays** (hoặc dấu › cạnh Display): *Laptop Screen Only*, *Duplicate*, *Extend*, *Second Screen Only*. Xem [Displays](#displays) |
| Các module phụ: độ sáng bàn phím, pin… | Đèn bàn phím, Keep Awake (Caffeine), Chụp màn hình, Khoá màn hình, % pin |
| Bấm ra ngoài hoặc nhấn Esc để đóng; hiệu ứng mờ dần và trượt nhẹ | Giống vậy |

## 2. Chế độ hiển thị

**Ngôn ngữ** (Settings › Language): Auto theo ngôn ngữ hệ thống; cũng có thể chọn English, Tiếng Việt, 简体中文, 日本語 hoặc 한국어. Đổi ngôn ngữ thì GlassDeck tự khởi động lại. Bản dịch nằm trong `glassdeck/i18n_data.py`; câu nào chưa dịch sẽ hiện tiếng Anh.

**Chất liệu** (Settings, thử nghiệm): **Đặc (Solid)** là panel nền kín, dễ đọc nhất. **Frosted** làm mờ trực tiếp màn hình và cửa sổ phía sau panel (một extension Cinnamon nhỏ lo việc này, tự cài khi bạn chọn Glass) cùng viền kính sáng. **Clear** bỏ nền panel, chỉ còn các ô nổi trên màn hình; chữ không có ô bên dưới là chữ đen viền trắng. **Thanh kéo**: Thick (mặc định) hoặc Thin. Có thể chọn giao diện **Sáng / Tối / Tự động**. Tự động theo theme GTK đang dùng: sáng hay tối đúng như theme, cùng màu nhấn của theme, và đổi ngay khi bạn đổi theme (màu nhấn do bạn tự chọn thì được giữ nguyên).

Chế độ **Transparent** đang tạm cất vì Cinnamon chưa làm được blur thời gian thực phía sau cửa sổ. Mã nguồn vẫn giữ, có thể bật lại bằng `GLASSDECK_EXPERIMENTAL=1`. Xem [experimental/README.vi.md](experimental/README.vi.md).

## 3. Cài đặt

Cài từ file `.deb` của bản phát hành (cho toàn hệ thống): xem mục *Cài nhanh* ở trên. Tự build `.deb`:

```bash
./packaging/build-deb.sh                      # tạo dist/glassdeck_<version>_all.deb
sudo apt install ./dist/glassdeck_1.31.1_all.deb
```

Gói cài vào `/usr/lib/glassdeck`, có lệnh `/usr/bin/glassdeck`, và tự mở khi đăng nhập qua `/etc/xdg/autostart`. Gỡ bằng `sudo apt remove glassdeck`. Nếu đang bật bộ lọc màu, hãy tắt trước (hoặc tắt *GlassDeck Color Filters* trong *System Settings › Extensions*), nếu không màn hình sẽ vẫn bị lọc màu.

**Cập nhật:** Update Manager không biết tới file `.deb` cài tay, nên GlassDeck tự hỏi GitHub mỗi ngày một lần. Khi có bản mới, một dòng **Update available** hiện ở dưới cùng panel: bấm vào là GlassDeck tải file `.deb` mới, kiểm tra (mã SHA-256 từ GitHub, tên gói và phiên bản), cài sau khi hỏi mật khẩu, rồi tự khởi động lại vào bản mới. Nút **×** ẩn dòng này cho tới bản kế tiếp. Trong *Edit GlassDeck… › Updates* có nút **Check Now** và công tắc tắt việc kiểm tra hằng ngày. Việc kiểm tra không gửi dữ liệu cá nhân nào, nhưng GitHub sẽ thấy địa chỉ IP của bạn. (Các bản trước 1.11 chưa có tính năng này, nên cần cập nhật tay một lần.)

Hoặc cài riêng cho tài khoản của bạn, không cần gói:

```bash
./install.sh
```

Script chép GlassDeck vào `~/.local/share/glassdeck`, tạo lệnh `~/.local/bin/glassdeck`, thêm vào menu ứng dụng, bật **mở khi đăng nhập** và khởi động luôn. Dùng `./install.sh --no-autostart` nếu không muốn tự mở khi đăng nhập. Gỡ bằng `./uninstall.sh` (thêm `--purge` để xoá luôn cấu hình).

Thư viện cần có (Linux Mint đã cài sẵn): `python3-gi`, `gir1.2-gtk-3.0`, `python3-gi-cairo`, `gir1.2-xapp-1.0`, `python3-xlib`. Công cụ hệ thống dùng: `nmcli`, `bluetoothctl`, `rfkill`, `pactl`, `gnome-screenshot`. Thiếu công cụ nào thì nút tương ứng sẽ ẩn.

> ⚠️ **Xung đột hot corner:** nếu Cinnamon đang gán một hành động cho góc trên phải (ví dụ Scale), hành động đó sẽ chạy trước GlassDeck. Tắt nó trong **Edit GlassDeck…** (có sẵn nút) hoặc trong *System Settings › Hot Corners*.

## 4. Sử dụng

Cách mở panel:

- Chạm chuột vào góc trên phải: panel mở ngay. Nếu muốn tránh mở nhầm, chọn *Hold* trong Edit GlassDeck… để phải giữ chuột ở đó N giây (có vòng tiến trình nhỏ).
- Bấm icon GlassDeck trên panel Cinnamon.
- Chạy `glassdeck --toggle`. Có thể gán lệnh này cho phím tắt trong *Keyboard › Shortcuts › Custom*.

Các lệnh khác:

```
glassdeck                    chạy nền (daemon)
glassdeck --toggle | --show | --hide
glassdeck --grayscale          bật/tắt bộ lọc màu
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte
glassdeck --trigger hotcorner|dwell|off   (hotcorner = mở ngay)
glassdeck --quit
```

Cài đặt nằm trong panel, mục **Edit GlassDeck…**:

- chất liệu, giao diện
- cách mở bằng góc (*Instant* = mở ngay, *Hold* = giữ chuột N giây, *Off* = tắt)
- thời gian giữ chuột
- hiện/ẩn icon trên panel
- mở khi đăng nhập
- bỏ qua góc khi đang có app toàn màn hình
- **Edit Controls…**: ẩn/hiện từng ô (Airplane Mode, Focus, Dark Mode, Night Light, Keyboard Brightness, Keep Awake, Color Filters, Displays, Screenshot, Lock Screen, Battery) và đổi thứ tự các module (Display, Sound, Microphone, Now Playing, Quick actions). Có nút Reset.

Khi panel mở, mọi thứ cập nhật ngay theo sự kiện của hệ thống: bấm phím âm lượng, cắm tai nghe, kết nối Bluetooth, đổi bài… Không có đọc lại định kỳ. Khi panel đóng, các tiến trình theo dõi (`pactl subscribe`, `nmcli monitor`, `rfkill event`) cũng dừng. Các phím âm lượng, tắt tiếng, tắt micro và độ sáng (Fn+F hoặc núm vặn âm lượng) vẫn dùng được khi panel đang mở, và thanh kéo chạy theo ngay khi bạn bấm.

### Phím tắt

*Edit GlassDeck… › Keyboard Shortcuts…* cho phép đặt phím cho: mở / đóng panel, trang Displays, bật / tắt bộ lọc màu, từng bộ lọc (Grayscale và ba loại chỉnh màu mù màu), Night Light, Dark Mode, Focus và Keep Awake. Bấm vào một dòng rồi nhấn tổ hợp phím (có Ctrl, Alt hoặc Super); Backspace để xoá. **Use suggested shortcuts** điền các phím gợi ý cho mục chưa đặt, bỏ qua phím đã có người dùng. Không phím nào được gán nếu bạn chưa chọn. Đây là phím tắt tùy chỉnh bình thường của Cinnamon nên dùng được cả khi panel đóng. Trang này cũng hiện phím chụp màn hình của Cinnamon (Print…).

Các lệnh tương ứng cũng chạy được trong terminal: `glassdeck --filter grayscale|deutan|protan|tritan|crt`, `glassdeck --do dark|night|focus|awake`, `glassdeck --page display`.

**Chụp màn hình có trình chỉnh sửa.** Bấm ô Chụp màn hình (hoặc chạy `glassdeck --snip`, hoặc đặt phím cho *Chụp màn hình có chỉnh sửa* trong Phím tắt; phím chụp của hệ thống vẫn như cũ) là màn hình đóng băng ngay: kéo chọn một vùng rồi vẽ lên bằng thanh công cụ kính mờ: đường thẳng, mũi tên, hình chữ nhật, hộp đặc, elip, elip đặc, bút, bút dạ (kiểu **Cọ** hoặc **Hình khối**), chữ, số thứ tự và làm mờ ô vuông. Giữ **Ctrl** khi vẽ để có hình vuông, hình tròn đều, hoặc đường thẳng và mũi tên ngang, dọc, chéo 45°. *Kiểu nét* cho đường, mũi tên, khung và nét bút: liền, gạch đứt, chấm, gạch chấm, hoặc chuỗi trái tim, hoa, ngôi sao… Thẻ bên cạnh vùng chọn có 18 màu sẵn, bộ chọn màu đầy đủ, thanh **độ trong suốt** và **cỡ nét** (lăn chuột cũng đổi cỡ), công tắc **Lớp**, công tắc **Bo góc** (góc squircle cho ảnh lưu, sao chép và ghim; mặc định góc vuông) và danh sách lớp. Khi bật Lớp, mỗi hình giữ riêng: ẩn, xoá, chọn, đổi thứ tự trong danh sách, giữ **Ctrl và kéo** để di chuyển hình, hoặc dùng *Sửa hình đã vẽ* để đổi kiểu; tắt Lớp để vẽ phẳng như Flameshot. Enter để sao chép, Ctrl+S lưu vào Pictures, nút ghim để ảnh nổi trên màn hình, Ctrl+Z / Ctrl+Shift+Z hoàn tác và làm lại, Ctrl+A chọn cả màn hình, Space hoặc chuột phải ẩn các bảng, F1 bật/tắt hướng dẫn trên màn hình, Esc để huỷ. Thanh công cụ tự tránh khi bạn vẽ, và thẻ bên dính vào cạnh màn hình khi vùng chọn quá lớn. Bấm phải vào ô để chọn Toàn màn hình / Cửa sổ / Vùng chọn. Tắt trình chỉnh sửa trong Cài đặt › *Chụp vùng sẽ mở trình chỉnh sửa* để quay về chụp vùng thường.

**Chụp một cửa sổ.** Ở màn chụp, giữ **Alt** và bấm vào cửa sổ để chọn đúng cửa sổ đó (lấy hình của chính cửa sổ đó, kể cả phần đang bị cửa sổ khác che).

**Trình chỉnh sửa.** *Mở trong trình chỉnh sửa* (ở bảng bên của màn chụp, hoặc menu ảnh ghim) mở ảnh trong cửa sổ riêng, các lớp vẫn sửa được: đặt ảnh lên nền (abstract nhiều màu, đen, xám, trắng, màu tùy chỉnh, không nền, hoặc ảnh của bạn trong thư mục tự chọn), chỉnh lề và bo góc, thêm tiêu đề và mô tả, rồi sao chép, lưu, lưu thành hoặc ghim. Giữ Ctrl để hiện icon di chuyển trên các hình; hình đang chọn có tay nắm để đổi kích thước. Ảnh ghim có menu chuột phải (sao chép, lưu thành, ghim/bỏ ghim, ẩn, đóng tất cả).

### Color Filters

Giống *Trợ năng › Bộ lọc màu* trên điện thoại. **Nhấp** vào ô **Color Filters** để bật/tắt bộ lọc; **nhấp chuột phải** để chọn loại bộ lọc và cường độ:

- **Grayscale**: đen trắng.
- **Red–Green** (đỏ–lục): hai loại, *Deuteranomaly* (yếu màu lục, phổ biến nhất) và *Protanomaly* (yếu màu đỏ).
- **Blue–Yellow** (lam–vàng): *Tritanomaly* (yếu màu lam).
- **CRT monitor** (Màn hình CRT): dòng quét, sọc phốt-pho và góc tối dần như màn hình đời cũ, dành cho game retro. Có tác dụng cả khi chơi toàn màn hình. [Có chín kiểu để chọn](#màn-hình-crt).

<img src="docs/images/panel-filters.png" width="300" alt="The Color Filters page">

#### Grayscale

<img src="docs/images/grayscale.gif" width="640" alt="Turning on Grayscale from the panel">

Grayscale chuyển cả màn hình sang đen trắng. Màu sắc là thứ kéo mắt ta đi: chấm đỏ thông báo, icon rực rỡ, ảnh thu nhỏ sặc sỡ. Bỏ màu đi, màn hình lắng xuống và chữ nghĩa nổi lên.

- **Viết lách:** trang viết mộc như giấy, ít thứ tranh giành sự chú ý.
- **Đọc tài liệu, PDF:** gần với đọc sách giấy hay máy đọc e-ink, đỡ mỏi mắt khi đọc lâu.
- **Thư giãn buổi tối:** kết hợp với Night Light cho màn hình dịu và ít kích thích hơn.
- **Kiểm tra thiết kế:** nhìn nhanh xem chữ và hình còn nổi bật khi không có màu hay không (kiểm tra độ tương phản / sáng tối).

#### Màn hình CRT

Game cũ được vẽ cho màn hình thời đó. Bộ lọc này mang màn hình ấy trở lại, phủ lên game và trình giả lập, trong cửa sổ hoặc toàn màn hình.

<img src="docs/images/crt-before-after.jpg" width="830" alt="Cùng một thác nước: pixel sắc nét và qua bộ lọc CRT, các sọc tan thành nước trong suốt">

Kiểu **Máy game + TV** làm đúng việc của dây video TV ngày xưa: nhòe ngang khoảng hai pixel của game. Nhiều game cũ chỉ vẽ các cột xen kẽ của thác nước hay bóng đổ và trông vào điều đó; trên màn hình ngày nay bạn thấy sọc, còn ở đây bạn lại nhìn xuyên qua làn nước.

<img src="docs/images/panel-crt.png" width="260" align="right" alt="Phần CRT trong trang Bộ lọc màu">

**Cỡ pixel của game** phải khớp với game. *Tự động* hợp với đa số game console toàn màn hình; nếu chơi trong cửa sổ, kéo thanh tới khi sọc biến mất.

Các kiểu khác:

- **Tiêu chuẩn**: dòng quét, sọc phốt-pho, hơi rực sáng
- **Máy thùng**: dòng quét đậm, màu rực
- **TV gia đình**: nét mềm, màu lem nhẹ
- **TV cũ mòn**: bạc màu, có bóng mờ, góc tối
- **Màn hình PC**: mảnh nhất, dễ đọc chữ nhất
- **TV đen trắng**, **xanh lá** và **hổ phách**: một màu

Trong terminal: `glassdeck --crt blend` (hoặc `classic`, `arcade`, `tv`, `worn`, `pc`, `bw`, `green`, `amber`) để bật, `glassdeck --filter crt` để bật hoặc tắt.

<br clear="right">

<img src="docs/images/crt-kinds.jpg" width="830" alt="Chín kiểu CRT">

<img src="docs/images/crt-scenes.jpg" width="830" alt="Chín kiểu CRT">

*Các cảnh được vẽ riêng để minh họa, không phải game có thật. Hãy tắt bộ lọc CRT hoặc làm mịn của trình giả lập, nếu không hai hiệu ứng sẽ chồng lên nhau.*

#### Chỉnh màu cho người mù màu

Khoảng 1/12 nam giới và 1/200 nữ giới nhìn một số màu thành giống nhau: thường là đỏ và lục, hiếm hơn là lam và vàng. Bộ lọc chỉnh màu đẩy các màu đó xa nhau ra để dễ phân biệt hơn: trong biểu đồ, bản đồ, đèn trạng thái, code tô màu, game. Hãy chọn loại hợp với mắt bạn rồi chỉnh cường độ đến khi các màu dễ nhầm trông khác hẳn nhau.

![Before and after: a red–green chart as seen with red–green color blindness, without and with the filter](docs/images/colorblind-before-after.png)

Bộ lọc không trả lại khả năng nhìn màu bình thường, và cũng làm lệch các màu khác một chút. Đây là tính năng mới nên rất mong phản hồi từ người mù màu (xem [Cần góp ý](#8-cần-góp-ý)).

Bộ lọc giữ nguyên cho tới khi bạn tắt, kể cả sau khi đăng nhập lại. `glassdeck --grayscale` bật/tắt bộ lọc đã chọn, nên bạn có thể gán phím tắt trong *Keyboard › Shortcuts › Custom*.

Hiệu ứng do compositor của Cinnamon vẽ (một extension Cinnamon nhỏ, GlassDeck tự cài và bật lần đầu bạn dùng). Profile màu / calibration và Night Light không bị đụng tới. Con trỏ chuột không bị lọc, và một số game hay video toàn màn hình có thể không bị lọc.

Cấu hình lưu ở `~/.config/glassdeck/config.json`; file này còn có `corner_size`, `accent` và `show_dwell_indicator`.

Tài nguyên: khoảng 60–75 MB RAM, CPU gần 0% khi rảnh.

### Displays

Dùng khi cắm màn hình ngoài hoặc máy chiếu, giống Win+P trên Windows. Bấm ô **Displays** (hoặc dấu **›** cạnh *Display*) rồi chọn:

- **Laptop Screen Only**: chỉ dùng màn hình laptop, tắt các màn hình kia.
- **Duplicate**: mọi màn hình hiện cùng một nội dung, ở độ phân giải lớn nhất mà tất cả đều hỗ trợ. Dùng khi thuyết trình.
- **Extend**: màn hình kia trở thành phần mở rộng của desktop, nằm bên phải màn hình laptop.
- **Second Screen Only**: tắt màn hình laptop, chỉ dùng màn hình ngoài.

Sau đó Cinnamon hỏi *Keep these display settings?*. Nếu không bấm gì, sau vài giây nó tự quay về cấu hình cũ, nên máy chiếu không lên hình cũng không làm bạn bị kẹt. Cinnamon nhớ lựa chọn cho từng màn hình. Muốn đổi vị trí hay độ phân giải thì vào **Display Settings…** ở cuối trang.

## 5. Extension trình duyệt: chuyển đúng tab đang phát

> **Đang tạm ẩn.** Mặc định, bấm Now Playing chỉ đưa cửa sổ trình duyệt lên trước. Muốn thử tính năng dưới đây, chạy GlassDeck với `GLASSDECK_EXPERIMENTAL=1`.

Bấm Now Playing sẽ đưa app đang phát lên trước. Với trình duyệt, extension **GlassDeck Media Bridge** giúp chuyển tới đúng tab (ví dụ đúng tab YouTube). Chạy được trên Chrome, Brave và các trình duyệt dựa trên Chromium.

**Cách hoạt động:**

- GlassDeck mở một WebSocket server tại `127.0.0.1:47819`.
- Extension kết nối vào đó. Kết nối không đến từ đúng extension ID sẽ bị từ chối, nên trang web không gọi vào được.
- Khi bấm Now Playing, GlassDeck gửi tên bài cho extension. Extension tìm tab đang phát và chuyển sang, rồi GlassDeck đưa cửa sổ trình duyệt lên trước.
- Cách này chạy được cả với Brave bản Flatpak, vốn không dùng được "native messaging" nhưng có quyền mạng.

**Cài extension** (mỗi trình duyệt một lần). GlassDeck tự chép extension vào `~/.local/share/glassdeck-browser-extension`. Sau đó:

1. Mở `chrome://extensions` (hoặc `brave://extensions`).
2. Bật **Developer mode**.
3. Bấm **Load unpacked** và chọn thư mục trên. Trong hộp chọn file, nhấn `Ctrl+L` rồi dán đường dẫn.

Với **Brave Flatpak**, cấp quyền đọc thư mục đó trước rồi khởi động lại Brave:

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

Kiểm tra kết nối bằng `glassdeck --extension`, hoặc xem mục *Browser tab switching* trong **Edit GlassDeck…**.

## 6. Thay các applet Wi‑Fi, âm thanh, Bluetooth trên panel

GlassDeck đã làm được việc của applet Wi‑Fi và âm thanh, nên có thể gỡ hai applet đó khỏi panel Cinnamon. Nên giữ applet pin để luôn thấy % pin.

Với Bluetooth, **đừng gỡ blueman**: nó lo hộp thoại ghép đôi (PIN) và nhận file. Chỉ cần ẩn icon bằng một script `~/.local/bin/blueman-tray` rỗng, thoát ngay. Script này thay cho icon khay của blueman, còn dịch vụ chạy nền vẫn hoạt động (cần `~/.local/bin` đứng đầu trong `PATH`).

Sao lưu cấu hình panel trước khi gỡ (`gsettings get org.cinnamon enabled-applets`) để có thể khôi phục.

## 7. Cấu trúc mã nguồn

```
bin/glassdeck          launcher
glassdeck/app.py       Gtk.Application (một instance), CLI, theo dõi hot corner, tray, caffeine, autostart
glassdeck/panel.py     cửa sổ panel: vẽ bằng cairo, các trang Wi‑Fi/Bluetooth/Sound/Settings, grab và đóng panel
glassdeck/widgets.py   các control kiểu macOS (ô, nút tròn, thanh trượt, segmented)
glassdeck/style.py     CSS sinh theo chất liệu × giao diện
glassdeck/live.py      cập nhật trực tiếp theo sự kiện (pactl, nmcli, rfkill, D-Bus, gsettings)
glassdeck/backends.py  tích hợp hệ thống: nmcli, bluetoothctl, rfkill, pactl, gsettings, D-Bus của Cinnamon và UPower, MPRIS
glassdeck/bridge.py    WebSocket server cho extension trình duyệt
browser-extension/     extension "GlassDeck Media Bridge" (Chrome/Brave, MV3)
experimental/          mã đang tạm cất: Transparent, blur bằng ảnh chụp
```

**Giới hạn:**

- Chỉ chạy trên X11. Cinnamon mặc định dùng X11; trên Wayland không đọc được vị trí chuột toàn màn hình.

## 8. Cần góp ý

**Tác giả đã thử, rất mong thêm phản hồi.** Các tính năng này chạy tốt trên máy tác giả; báo cáo từ phần cứng khác sẽ giúp rất nhiều:

- Kết nối / ngắt thiết bị Bluetooth, và ghép đôi thiết bị mới từ mục *Other Devices*
- Kết nối mạng Wi‑Fi mới có mật khẩu

**Chưa được thử.** Đã viết xong nhưng chưa thử trên thiết bị thật:

- Kết nối / ngắt VPN và Ethernet (trang Wi‑Fi)
- % pin thiết bị Bluetooth (BlueZ `Battery1`)

**Đặc biệt cần: người mù màu.** Bộ lọc Red–Green hay Blue–Yellow có giúp bạn phân biệt màu dễ hơn không? Loại nào và cường độ bao nhiêu hợp với bạn?

Hãy [mở issue](https://github.com/papersciencemind-maker/glassdeck/issues) kể bạn đã thử gì và kết quả ra sao.

## 9. Giấy phép

MIT — xem [LICENSE](LICENSE).
