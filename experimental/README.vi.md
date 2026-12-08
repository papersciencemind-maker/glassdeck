# Experimental / shelved

[English](README.md) · **Tiếng Việt**

## Chế độ Transparent (tạm cất)

Mã nguồn vẫn còn trong app, chỉ bị ẩn. Có hai phần:

- bảng màu `"transparent"` trong `glassdeck/style.py`;
- các nhánh `mode != "matte"` trong `Panel._draw()` của `glassdeck/panel.py`.

Cách bật lại để thử:

```bash
glassdeck --quit
GLASSDECK_EXPERIMENTAL=1 glassdeck &
GLASSDECK_EXPERIMENTAL=1 glassdeck --mode transparent
```

**Vì sao tạm cất:** nếu không có blur phía sau, chữ và icon khó đọc trên hình nền sáng hoặc nhiều chi tiết.

## Hướng làm blur sau này

1. **Blur bằng ảnh chụp** (`snapshot_blur.py`). Đã thử, đây chính là chế độ "Translucent" cũ. Ảnh mờ là ảnh tĩnh nên không cập nhật khi nội dung phía sau thay đổi.
2. **Extension Cinnamon (JS).** Muffin không hỗ trợ blur-behind cho cửa sổ X11 như KWin (`_KDE_NET_WM_BLUR_BEHIND_REGION`). Có thể viết một extension, đặt một `Clutter.Clone` của nền desktop và các cửa sổ, cắt đúng vùng panel và gắn `Clutter.BlurEffect`, rồi đặt nó ngay dưới actor của cửa sổ GlassDeck. GlassDeck báo vùng panel cho extension qua D-Bus hoặc một X property. Đây là cách duy nhất cho blur thời gian thực trên Cinnamon/X11. Cần chú ý: không clone chính cửa sổ GlassDeck (sẽ đệ quy), và tốn GPU hơn.
3. **Kiểu "chỉ còn các ô".** Nền panel trong suốt hẳn, chỉ còn các ô và icon nổi trên desktop. Cách này dễ đọc khi có blur (cách 2); nếu không có blur thì nên kèm bóng đổ đậm cho từng ô.

## Chuyển đúng tab trình duyệt (tạm ẩn)

Gồm extension trong `browser-extension/` và `glassdeck/bridge.py`. Cách bật lại để thử:

```bash
glassdeck --quit
GLASSDECK_EXPERIMENTAL=1 glassdeck &
```

Cách cài extension xem mục 5 trong [README chính](../README.vi.md).
