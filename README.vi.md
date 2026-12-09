# GlassDeck

[English](README.md) · **Tiếng Việt**

Control Center kiểu macOS cho **Linux Mint (Cinnamon, X11)**. Viết bằng Python + GTK3, không cần sudo.

## Cài nhanh

Tải file `.deb` ở [bản phát hành mới nhất](https://github.com/papersciencemind-maker/glassdeck/releases/latest) rồi cài:

```bash
sudo apt install ./glassdeck_1.9.1_all.deb
```

Sau đó đưa chuột vào góc trên bên phải màn hình, hoặc bấm icon GlassDeck trên panel.

## 1. Control Center của macOS hoạt động thế nào

Tóm tắt từ macOS Ventura/Sonoma/Sequoia:

| Đặc điểm của macOS | Cách GlassDeck làm |
|---|---|
| Mở từ biểu tượng ở góc phải menu bar, panel thả xuống **góc trên bên phải** | Đưa chuột vào góc trên phải là **mở ngay** (hot corner). Cũng có thể bấm icon trên panel hoặc chạy `glassdeck --toggle` |
| Panel bo góc, chất liệu "vibrancy" | Chất liệu **Matte** (Transparent đang tạm cất, xem `experimental/`) |
| Các ô (module) bo tròn, xếp lưới 4 cột | Giữ đúng bố cục đó |
| Ô lớn kết nối: Wi‑Fi, Bluetooth, AirDrop. Bấm icon để bật/tắt, bấm chữ để mở danh sách chi tiết | Wi‑Fi, Bluetooth, **Airplane Mode** (Linux không có AirDrop). Bấm vào chữ để mở danh sách mạng hoặc thiết bị |
| Focus (Không làm phiền), Stage Manager, Screen Mirroring | Focus (tắt thông báo Cinnamon), **Dark Mode**, **Night Light** |
| Thanh trượt Display và Sound dày, có icon nằm trong thanh | Giống vậy, thêm thanh **Microphone**. Bấm icon để tắt tiếng, bấm `›` để chọn loa hoặc mic |
| Trang Wi‑Fi có thêm VPN, mạng dây | Trang Wi‑Fi có mục **Ethernet** và **VPN** (bật/tắt), chỉ hiện khi máy có. Dòng Wi‑Fi ghi thêm "· VPN" khi VPN đang bật |
| Chỉnh âm lượng từng app | Trang Sound (bấm `›`) có mục **Applications**: thanh âm lượng riêng cho từng app đang phát, bấm icon để tắt tiếng app đó |
| Liệt kê thiết bị Bluetooth ở gần để kết nối | Nút **Scan for Devices** trong trang Bluetooth liệt kê thiết bị ở gần trong mục *Other Devices* (tự dừng sau 30 giây). Bấm vào để ghép đôi và kết nối; hộp nhập PIN do blueman hiện |
| Hiện % pin của AirPods/thiết bị Bluetooth | % pin thiết bị Bluetooth đọc từ BlueZ, hiện ở dòng Bluetooth và trong danh sách thiết bị |
| "Edit Controls": chọn module nào hiện và thứ tự | **Edit Controls…**: bật/tắt từng ô, đổi thứ tự các module |
| Hot corner không bật khi đang xem video/chơi game toàn màn hình | Giống vậy (tắt được trong cài đặt) |
| Now Playing: ảnh bìa, tên bài, các nút phát nhạc | Đọc qua MPRIS (Spotify, Chrome, Brave, Firefox, VLC, Rhythmbox…) |
| Trợ năng: Color Filters › Grayscale | Ô **Grayscale**: màn hình đen trắng như trên điện thoại. Làm bằng compositor của Cinnamon (một extension Cinnamon nhỏ, GlassDeck tự cài và bật lần đầu dùng), nên không đụng tới profile màu / calibration và Night Light. Giữ nguyên sau khi đăng nhập lại. Có lệnh `glassdeck --grayscale` để gán phím tắt |
| Các module phụ: độ sáng bàn phím, pin… | Đèn bàn phím, Keep Awake (Caffeine), Chụp màn hình, Khóa màn hình, % pin |
| Bấm ra ngoài hoặc nhấn Esc để đóng. Có hiệu ứng mờ dần và trượt nhẹ | Giống vậy |

## 2. Chế độ hiển thị

Hiện chỉ có **Matte**: panel có nền đặc, không xuyên thấu, dễ đọc nhất. Có thể chọn giao diện **Sáng / Tối / Tự động** (theo màu của hệ thống).

Chế độ **Transparent** đang tạm cất vì Cinnamon chưa làm được blur thời gian thực phía sau cửa sổ. Mã nguồn vẫn giữ nguyên, có thể bật lại bằng `GLASSDECK_EXPERIMENTAL=1`. Xem [experimental/README.vi.md](experimental/README.vi.md).

## 3. Cài đặt

```bash
./install.sh
```

Hoặc cài bằng gói .deb (cho toàn hệ thống):

```bash
./packaging/build-deb.sh                      # tạo dist/glassdeck_<version>_all.deb
sudo apt install ./dist/glassdeck_1.9.1_all.deb
```

Gói .deb cài vào `/usr/lib/glassdeck`, lệnh `/usr/bin/glassdeck`, và tự mở khi đăng nhập qua `/etc/xdg/autostart`. Gỡ bằng `sudo apt remove glassdeck`. Nếu đang bật Grayscale, hãy tắt trước (hoặc tắt *GlassDeck Grayscale* trong *System Settings › Extensions*), nếu không màn hình sẽ vẫn đen trắng.

Với `./install.sh`, script sẽ chép GlassDeck vào `~/.local/share/glassdeck`, tạo lệnh `~/.local/bin/glassdeck`, thêm vào menu ứng dụng, bật **mở khi đăng nhập** và khởi động luôn. Nếu không muốn tự mở khi đăng nhập, dùng `./install.sh --no-autostart`. Gỡ cài đặt bằng `./uninstall.sh` (thêm `--purge` để xóa luôn cấu hình).

Thư viện cần có (Linux Mint đã cài sẵn): `python3-gi`, `gir1.2-gtk-3.0`, `python3-gi-cairo`, `gir1.2-xapp-1.0`. Công cụ hệ thống dùng: `nmcli`, `bluetoothctl`, `rfkill`, `pactl`, `gnome-screenshot`. Thiếu công cụ nào thì nút tương ứng sẽ bị ẩn.

> ⚠️ **Xung đột hot corner:** nếu Cinnamon đang gán một hành động cho góc trên phải (ví dụ Scale), hành động đó sẽ chạy trước GlassDeck. Tắt nó trong **Edit GlassDeck…** (có sẵn nút) hoặc vào *System Settings › Hot Corners*.

## 4. Sử dụng

Cách mở panel:

- Đưa chuột chạm góc trên phải: panel mở ngay. Nếu muốn tránh mở nhầm, chọn *Hold* trong Edit GlassDeck… để phải giữ chuột N giây (có vòng tiến trình nhỏ).
- Bấm icon GlassDeck trên panel Cinnamon.
- Chạy lệnh `glassdeck --toggle`. Có thể gán lệnh này cho phím tắt trong *Keyboard › Shortcuts › Custom*.

Các lệnh khác:

```
glassdeck                    chạy nền (daemon)
glassdeck --toggle | --show | --hide
glassdeck --grayscale          bật/tắt màn hình đen trắng
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte                 (chấp nhận cả "mate")
glassdeck --trigger hotcorner|dwell|off   (hotcorner = mở ngay)
glassdeck --quit
```

Đổi cài đặt trong panel qua **Edit GlassDeck…**:

- chất liệu, giao diện
- cách mở bằng góc (*Instant* = mở ngay, *Hold* = giữ chuột N giây, *Off* = tắt)
- thời gian giữ chuột
- hiện/ẩn icon trên panel
- mở khi đăng nhập
- bỏ qua góc khi đang có app toàn màn hình
- **Edit Controls…**: bật/tắt từng ô (Airplane Mode, Focus, Dark Mode, Night Light, Keyboard Brightness, Keep Awake, Screenshot, Lock Screen, Battery) và đổi thứ tự các module (Display, Sound, Microphone, Now Playing, Quick actions). Có nút Reset.

Khi panel mở, mọi thứ cập nhật ngay theo sự kiện của hệ thống: đổi âm lượng bằng phím, cắm tai nghe, kết nối Bluetooth, đổi bài nhạc… Panel không cần đọc lại định kỳ. Khi panel đóng, các tiến trình theo dõi (`pactl subscribe`, `nmcli monitor`, `rfkill event`) cũng tắt.

Cấu hình lưu ở `~/.config/glassdeck/config.json`. File này còn có `corner_size`, `accent` và `show_dwell_indicator`.

## 5. Extension trình duyệt: chuyển đúng tab đang phát

> **Đang tạm ẩn.** Mặc định, bấm Now Playing chỉ đưa cửa sổ trình duyệt lên trước. Muốn bật lại phần dưới đây để thử thì chạy GlassDeck với `GLASSDECK_EXPERIMENTAL=1`.

Bấm vào ô Now Playing sẽ đưa app đang phát lên trước. Với trình duyệt, cần thêm extension **GlassDeck Media Bridge** thì mới chuyển được đúng tab (ví dụ đúng tab YouTube). Extension chạy được trên Chrome, Brave và các trình duyệt dựa trên Chromium.

**Cách hoạt động:**

- GlassDeck mở một WebSocket server tại `127.0.0.1:47819`.
- Extension kết nối vào server đó. Kết nối nào không đến từ đúng extension ID thì bị từ chối, nên trang web không gọi vào được.
- Khi bấm Now Playing, GlassDeck gửi tên bài cho extension. Extension tìm tab đang phát tên đó, chuyển sang tab ấy, rồi GlassDeck đưa cửa sổ trình duyệt lên trước.
- Cách này dùng được cả với Brave bản Flatpak. Brave Flatpak không chạy được kiểu "native messaging" thông thường, nhưng có quyền mạng.

**Cài extension** (làm một lần cho mỗi trình duyệt). GlassDeck tự chép extension vào `~/.local/share/glassdeck-browser-extension`. Sau đó:

1. Mở `chrome://extensions` (Brave thì mở `brave://extensions`).
2. Bật **Developer mode**.
3. Bấm **Load unpacked** và chọn thư mục trên. Trong hộp chọn file, nhấn `Ctrl+L` rồi dán đường dẫn.

Với **Brave Flatpak**, phải cấp quyền đọc thư mục đó trước, rồi khởi động lại Brave:

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

Kiểm tra extension đã kết nối chưa bằng `glassdeck --extension`, hoặc xem mục *Browser tab switching* trong **Edit GlassDeck…**.

## 6. Thay các applet Wi‑Fi, âm thanh, Bluetooth trên panel

GlassDeck đã làm được việc của applet Wi‑Fi và âm thanh, nên có thể gỡ hai applet đó khỏi panel Cinnamon. Applet pin vẫn giữ để luôn thấy % pin.

Với Bluetooth, **không gỡ blueman**: nó lo hộp thoại ghép đôi (PIN) và nhận file. Chỉ ẩn icon bằng một file `~/.local/bin/blueman-tray` rỗng. File này thay cho phần vẽ icon của blueman, còn phần chạy nền vẫn hoạt động.

Trước khi gỡ, cấu hình panel cũ được lưu trong `~/.config/glassdeck/restore-panel.sh`. Muốn khôi phục y như cũ:

```bash
~/.config/glassdeck/restore-panel.sh
```

## 7. Cấu trúc mã nguồn

```
bin/glassdeck          launcher
glassdeck/app.py       Gtk.Application (một instance duy nhất), CLI, theo dõi hot corner, tray, caffeine, autostart
glassdeck/panel.py     cửa sổ panel: vẽ kính (cairo), các trang Wi‑Fi/Bluetooth/Sound/Settings, grab và đóng panel
glassdeck/widgets.py   các control kiểu macOS (ô, nút tròn, thanh trượt, segmented)
glassdeck/style.py     CSS sinh động theo chế độ × giao diện
experimental/          mã đang tạm cất: Transparent, blur bằng ảnh chụp
glassdeck/live.py      cập nhật trực tiếp theo sự kiện (pactl, nmcli, rfkill, D-Bus, gsettings)
glassdeck/bridge.py    WebSocket server nói chuyện với extension trình duyệt
browser-extension/     extension "GlassDeck Media Bridge" (Chrome/Brave, MV3)
glassdeck/backends.py  tích hợp hệ thống: nmcli, bluetoothctl, rfkill, pactl, gsettings, D-Bus của Cinnamon và UPower, MPRIS
```

**Giới hạn:**

- Chỉ chạy trên X11. Cinnamon mặc định dùng X11; trên Wayland không đọc được vị trí chuột toàn màn hình.

## 8. Chưa được kiểm thử — cần người thử giúp

Các tính năng sau đã viết xong nhưng chưa thử được trên thiết bị thật. Nếu bạn thử, hãy mở issue báo kết quả:

- Kết nối / ngắt VPN và Ethernet (trang Wi‑Fi)
- Pin của thiết bị Bluetooth (BlueZ `Battery1`)
- Kết nối thiết bị Bluetooth từ GlassDeck
- Ghép đôi thiết bị Bluetooth mới từ mục *Other Devices*
- Kết nối Wi‑Fi mới có mật khẩu

## 9. Giấy phép

MIT — xem [LICENSE](LICENSE).
