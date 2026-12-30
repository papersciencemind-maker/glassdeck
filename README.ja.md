# GlassDeck

[English](README.md) · [Tiếng Việt](README.vi.md) · **日本語** · [简体中文](README.zh-CN.md) · [한국어](README.ko.md)

**Linux Mint（Cinnamon、X11）** 向けの macOS 風コントロールセンターです。Python + GTK3 で書かれており、実行に root 権限は不要です。

<p align="center">
  <img src="docs/images/panel-main.png" width="280" alt="GlassDeck panel">
  <img src="docs/images/color-filters.gif" width="520" alt="Color Filters: choosing Red–Green correction">
</p>

## インストール

[最新リリース](https://github.com/papersciencemind-maker/glassdeck/releases/latest) から `.deb` をダウンロードしてインストールします。

```bash
sudo apt install ./glassdeck_1.31.1_all.deb
```

マウスポインタを画面の右上隅に移動するか、パネルの GlassDeck アイコンをクリックすると開きます。

## 1. macOS のコントロールセンターとの対応

macOS Ventura / Sonoma / Sequoia をもとにした比較です。

| macOS | GlassDeck |
|---|---|
| メニューバー右のアイコンから開き、パネルが**右上**に表示される | ポインタを右上隅に移動すると**すぐに開きます**（ホットコーナー）。パネルのアイコンをクリックするか、`glassdeck --toggle` でも開けます |
| 角の丸いパネルと「Vibrancy」素材 | **Solid** 素材（Transparent は保留中。`experimental/` を参照） |
| 角の丸いモジュールを 4 列のグリッドに配置 | 同じレイアウト |
| 接続タイル：Wi‑Fi、Bluetooth、AirDrop。アイコンでオン／オフ、ラベルで詳細リスト | Wi‑Fi、Bluetooth、**機内モード**（Linux に AirDrop はありません）。ラベルをクリックするとネットワーク／デバイスの一覧が開きます |
| 集中モード（おやすみモード）、ステージマネージャ、画面ミラーリング | Focus（Cinnamon の通知を止める）、**ダークモード**、**Night Light** |
| アイコン入りの太い「ディスプレイ」「サウンド」スライダー | 同じです。さらに**マイク**スライダーがあります。アイコンでミュート、`›` で出力／入力デバイスを選択 |
| Wi‑Fi ページに VPN と有線ネットワークも表示 | Wi‑Fi ページに **Ethernet** と **VPN**（オン／オフ）があり、存在するときだけ表示されます。VPN 接続中は Wi‑Fi 行に「· VPN」と表示 |
| アプリごとの音量 | サウンドページ（`›`）の **Applications** に、再生中のアプリごとの音量スライダー。アイコンでそのアプリをミュート |
| Bluetooth モジュールで近くのデバイスに接続 | Bluetooth ページの **Scan for Devices** で、近くのデバイスが *Other Devices* に表示されます（30 秒で自動停止）。クリックでペアリングと接続。PIN の入力画面は blueman が表示します |
| AirPods / Bluetooth デバイスのバッテリー残量 | BlueZ から読み取ったバッテリー残量を Bluetooth 行とデバイス一覧に表示 |
| 「コントロールを編集」：表示するモジュールと順序を選ぶ | **Edit Controls…**：各タイルの表示／非表示、モジュールの並べ替え |
| フルスクリーンの動画やゲーム中はホットコーナーが反応しない | 同じです（設定でオフにできます） |
| 再生中の項目：アートワーク、曲名、再生ボタン | MPRIS 経由（Spotify、Chrome、Brave、Firefox、VLC、Rhythmbox など）。クリックで再生中のアプリへ移動。そのアプリだけの音量スライダー付きで、**×** を押すと次に再生が始まるまで隠れます |
| アクセシビリティ：カラーフィルタ（グレイスケール、色覚補正） | **Color Filters** タイル：書き物や読書のための紙のような白黒画面、または赤緑・青黄の色覚特性に合わせた色補正。[Color Filters](#color-filters) を参照 |
| 画面ミラーリング、外部ディスプレイ | **Displays** タイル（または Display の ›）：*Laptop Screen Only*、*Duplicate*、*Extend*、*Second Screen Only*。[Displays](#displays) を参照 |
| その他：キーボードの明るさ、バッテリーなど | キーボードバックライト、Keep Awake（スリープ防止）、スクリーンショット、画面ロック、バッテリー残量 |
| 外側クリックまたは Esc で閉じる。フェードとスライドのアニメーション | 同じです |

## 2. 外観

現在は **Solid** のみです。不透明な背景で、もっとも読みやすい素材です。外観は **ライト／ダーク／自動**から選べます。自動は GTK テーマに合わせ、テーマの実際の明暗とアクセントカラーを使い、テーマを切り替えるとすぐ反映されます（自分で選んだアクセントカラーはそのまま）。

**Transparent** は、Cinnamon がウィンドウ背後のリアルタイムぼかしにまだ対応していないため保留中です。コードは残してあり、`GLASSDECK_EXPERIMENTAL=1` で有効にできます。[experimental/README.md](experimental/README.md)（英語）を参照してください。

## 3. インストール方法

リリースの `.deb`（システム全体）は上の「インストール」を参照してください。`.deb` を自分でビルドする場合：

```bash
./packaging/build-deb.sh                      # dist/glassdeck_<version>_all.deb を作成
sudo apt install ./dist/glassdeck_1.31.1_all.deb
```

パッケージは `/usr/lib/glassdeck` にインストールされ、`/usr/bin/glassdeck` コマンドを提供し、`/etc/xdg/autostart` によりログイン時に起動します。削除は `sudo apt remove glassdeck`。カラーフィルタがオンの場合は先にオフにしてください（または *システム設定 › エクステンション* で *GlassDeck Color Filters* を無効にします）。そうしないとフィルタがかかったままになります。

**アップデート：** 手動でインストールした `.deb` はアップデートマネージャーの対象外なので、GlassDeck が 1 日 1 回 GitHub を確認します。新しいバージョンがあるとパネルの一番下に **Update available** のバーが表示されます。クリックすると GlassDeck が新しい `.deb` をダウンロードして確認し（GitHub の SHA-256、パッケージ名とバージョン）、パスワードを尋ねたうえでインストールし、新しいバージョンで再起動します。**×** で次のバージョンまでバーを隠せます。*Edit GlassDeck… › Updates* には **Check Now** と、毎日の確認をオフにするスイッチがあります。確認時に個人情報は送信しませんが、GitHub には IP アドレスが見えます。（1.11 より前のバージョンは確認しないので、一度だけ手動で更新してください。）

パッケージを使わず、自分のユーザーだけにインストールすることもできます。

```bash
./install.sh
```

GlassDeck を `~/.local/share/glassdeck` にコピーし、`~/.local/bin/glassdeck` を作成、アプリメニューに追加し、**ログイン時の起動**を有効にして起動します。ログイン時に起動しない場合は `./install.sh --no-autostart`。アンインストールは `./uninstall.sh`（`--purge` で設定も削除）。

必要なライブラリ（Linux Mint にはプリインストール済み）：`python3-gi`、`gir1.2-gtk-3.0`、`python3-gi-cairo`、`gir1.2-xapp-1.0`、`python3-xlib`。使用するシステムツール：`nmcli`、`bluetoothctl`、`rfkill`、`pactl`、`gnome-screenshot`。ツールがない場合、対応するコントロールは非表示になります。

> ⚠️ **ホットコーナーの競合：** Cinnamon が右上隅に動作（例：Scale）を割り当てていると、GlassDeck より先に実行されます。**Edit GlassDeck…**（専用ボタンあり）または *システム設定 › ホットコーナー* でオフにしてください。

## 4. 使い方

パネルを開く方法：

- 右上隅にポインタを当てると、すぐに開きます。誤って開くのを防ぐには、Edit GlassDeck… で *Hold* を選ぶと、N 秒間ポインタを置いたときだけ開きます（小さな進行リングが表示されます）。
- Cinnamon パネルの GlassDeck アイコンをクリック。
- `glassdeck --toggle` を実行。*キーボード › ショートカット › カスタム* でキーに割り当てられます。

その他のコマンド：

```
glassdeck                    バックグラウンドで実行（デーモン）
glassdeck --toggle | --show | --hide
glassdeck --grayscale          カラーフィルタのオン／オフ
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte
glassdeck --trigger hotcorner|dwell|off   (hotcorner = すぐに開く)
glassdeck --quit
```

設定はパネルの **Edit GlassDeck…** にあります。

- 素材、外観
- コーナーの動作（*Instant* = すぐに開く、*Hold* = N 秒置く、*Off* = オフ）
- 置いておく時間
- パネルアイコンの表示／非表示
- ログイン時に起動
- フルスクリーンのアプリ使用中はコーナーを無視
- **Edit Controls…**：各タイル（Airplane Mode、Focus、Dark Mode、Night Light、Keyboard Brightness、Keep Awake、Color Filters、Displays、Screenshot、Lock Screen、Battery）の表示／非表示と、モジュール（Display、Sound、Microphone、Now Playing、Quick actions）の並べ替え。リセットボタン付き。

パネルを開いている間は、システムのイベントに合わせてすべてがすぐに更新されます（音量キー、ヘッドフォンの接続、Bluetooth の接続、曲の変更など）。定期的なポーリングはしません。パネルを閉じると監視プロセス（`pactl subscribe`、`nmcli monitor`、`rfkill event`）も止まります。 ボリューム、ミュート、マイクミュート、明るさのキー（Fn+F キーやボリュームノブ）はパネルを開いている間も使え、押すとスライダーがすぐ動きます。

### キーボードショートカット

*Edit GlassDeck… › Keyboard Shortcuts…* で、パネルの開閉、Displays ページ、カラーフィルタのオン／オフ、各フィルタ（グレースケールと色覚補正 3 種）、Night Light、Dark Mode、Focus、Keep Awake にキーを割り当てられます。項目をクリックしてキー（Ctrl・Alt・Super を含む）を押します。Backspace で削除します。**Use suggested shortcuts** は未設定の項目に推奨キーを入れ、使用中のものは飛ばします。自分で設定するまで何も割り当てません。Cinnamon の通常のカスタムショートカットなので、パネルを閉じていても使えます。スクリーンショットのキー（Print など、Cinnamon の設定）も同じページに表示されます。

コマンドでも実行できます：`glassdeck --filter grayscale|deutan|protan|tritan|crt`、`glassdeck --do dark|night|focus|awake`、`glassdeck --page display`。

**エディタ付きスクリーンショット。** スクリーンショットのタイルをクリック（または `glassdeck --snip`、ショートカット設定で*エディタ付きスクリーンショット*に割り当てたキー。システムのスクリーンショットキーはそのままです）すると画面が静止します。矩形をドラッグし、すりガラスのツールバーで描き込めます：直線、矢印、四角、塗りつぶし、楕円、塗りつぶし楕円、ペン、蛍光ペン（**ブラシ**または**図形**）、テキスト、番号、モザイク。描きながら **Ctrl** を押すと正方形・正円、直線や矢印は水平・垂直・45° になります。*線のスタイル*で、線・矢印・枠線・ペンを実線、破線、点線、一点鎖線、ハート・花・星などの並びにできます。選択範囲の横のサイドカードには18色のプリセット、フルカラーピッカー、**不透明度**と**サイズ**のスライダー（ホイールでもサイズ変更）、**レイヤー**スイッチ、**角丸**スイッチ（保存・コピー・ピン留めの画像をスクワークルの角丸に。既定は直角）、レイヤー一覧があります。レイヤーをオンにすると各図形が独立し、一覧で非表示・削除・選択・順序変更ができ、**Ctrl を押しながらドラッグ**で図形を移動、*図形を編集*でスタイル変更ができます。オフにすると Flameshot のように画像へ直接描きます。Enter でコピー、Ctrl+S で Pictures に保存、ピンで画面上に固定、Ctrl+Z / Ctrl+Shift+Z で取り消し・やり直し、Ctrl+A で全画面選択、Space または右クリックでパネルを隠し、F1 で画面上のヒントを切り替え、Esc でキャンセル。描画中はツールバーが避け、選択範囲が大きすぎるときサイドカードは画面端に固定されます。タイルを右クリックすると全画面 / ウィンドウ / 範囲を選べます。設定の *Area screenshots open the editor* をオフにすると通常の範囲スクリーンショットに戻ります。

**ウィンドウ撮影。** 撮影画面で **Alt** を押しながらウィンドウをクリックすると、そのウィンドウを選択します（他のウィンドウに隠れた部分も含め、そのウィンドウ自体を撮ります）。

**エディタ。** *エディタで開く*（撮影画面のサイドカード、またはピン留め画像のメニュー）で別ウィンドウに開き、レイヤーは編集可能なままです。背景（カラフルな抽象、黒、グレー、白、任意の色、なし、選んだフォルダーの自分の画像）を付け、余白と角丸を調整し、タイトルとキャプションを追加して、コピー・保存・名前を付けて保存・ピン留めできます。Ctrl を押すと図形に移動アイコンが表示され、選択した図形はハンドルでサイズ変更できます。ピン留め画像には右クリックメニューがあります。

### Color Filters

スマートフォンの *アクセシビリティ › カラーフィルタ* と同じです。**Color Filters** タイルを**クリック**するとフィルタのオン／オフ、**右クリック**するとフィルタの種類と強さを選べます。

- **Grayscale**：白黒。
- **Red–Green**（赤緑）：*Deuteranomaly*（緑が弱い、最も多いタイプ）と *Protanomaly*（赤が弱い）の 2 種類。
- **Blue–Yellow**（青黄）：*Tritanomaly*（青が弱い）。
- **CRT monitor**（ブラウン管モニター）：走査線、蛍光体の縞、暗くなる四隅で昔の画面を再現します。レトロゲーム向けで、全画面のゲームにも効きます。[9 種類から選べます](#ブラウン管モニター)。

<img src="docs/images/panel-filters.png" width="300" alt="The Color Filters page">

#### Grayscale

<img src="docs/images/grayscale.gif" width="640" alt="Turning on Grayscale from the panel">

Grayscale は画面全体を白黒にします。目を引きつけるのは色です。赤い通知バッジ、鮮やかなアイコン、カラフルなサムネイル。色をなくすと画面が静かになり、文字が前に出てきます。

- **書き物：** 紙のような素朴な画面で、注意を奪うものが減ります。
- **資料や PDF を読む：** 紙の本や電子ペーパーで読む感覚に近く、長時間でも目が疲れにくくなります。
- **夜にくつろぐ：** Night Light と組み合わせると、やわらかく刺激の少ない画面になります。
- **デザインの確認：** 色がなくても文字や形が目立つか（コントラスト／明暗）をすぐに確認できます。

#### ブラウン管モニター

昔のゲームは、当時の画面に合わせて描かれていました。このフィルターは、ウィンドウでも全画面でも、ゲームやエミュレーターの上にその画面をよみがえらせます。

<img src="docs/images/crt-before-after.jpg" width="830" alt="同じ滝の、くっきりしたドットと CRT フィルターの比較。縞が透き通った水に変わる">

**ゲーム機とテレビ**は、テレビの映像ケーブルと同じように、ゲームのドット約 2 個分だけ横ににじませます。昔のゲームの多くは、滝や影を 1 列おきに描き、このにじみを当てにしていました。今の画面では縞に見えますが、ここでは再び水の向こうが透けて見えます。

<img src="docs/images/panel-crt.png" width="260" align="right" alt="カラーフィルターのページの CRT 部分">

**ゲームのドットの大きさ**はゲームに合わせる必要があります。全画面の家庭用ゲームなら、たいてい「自動」で合います。ウィンドウでは、縞が消えるまでスライダーを動かしてください。

そのほかの種類：

- **標準**：走査線と蛍光体の縞、少しのにじみ
- **アーケード筐体**：深い走査線と鮮やかな色
- **家庭用テレビ**：やわらかく、色が少しにじむ
- **くたびれたテレビ**：色あせ、ゴースト、暗い四隅
- **PC モニター**：いちばん細かく読みやすい
- **白黒テレビ**、**緑の端末**、**琥珀色の端末**：単色

ターミナルからは、`glassdeck --crt blend`（または `classic`、`arcade`、`tv`、`worn`、`pc`、`bw`、`green`、`amber`）でオン、`glassdeck --filter crt` でオン／オフを切り替えます。

<br clear="right">

<img src="docs/images/crt-kinds.jpg" width="830" alt="9 種類のブラウン管">

<img src="docs/images/crt-scenes.jpg" width="830" alt="9 種類のブラウン管">

*画面の場面は説明用に描いたもので、実在のゲームではありません。エミュレーター側の CRT や平滑化のフィルターは、効果が重ならないようにオフにしてください。*

#### 色覚補正

男性の約 12 人に 1 人、女性の約 200 人に 1 人は、一部の色が似て見えます。多いのは赤と緑、まれに青と黄です。補正フィルタはそうした色を引き離し、グラフ、地図、状態ランプ、色分けされたコード、ゲームなどで見分けやすくします。自分の目に合う種類を選び、見分けにくい色がはっきり違って見えるまで強さを調整してください。

![Before and after: a red–green chart as seen with red–green color blindness, without and with the filter](docs/images/colorblind-before-after.png)

通常の色覚を取り戻すものではなく、他の色も少し変わります。新しい機能なので、色覚特性のある方からのフィードバックを特に歓迎します（[フィードバック募集](#8-フィードバック募集) を参照）。

フィルタはオフにするまで、ログインし直してもオンのままです。`glassdeck --grayscale` で選んだフィルタをオン／オフできるので、*キーボード › ショートカット › カスタム* でキーを割り当てられます。

効果は Cinnamon のコンポジタが描画します（初回使用時に GlassDeck が小さな Cinnamon エクステンションをインストールして有効にします）。カラープロファイル／キャリブレーションと Night Light には一切触れません。マウスポインタにはフィルタがかからず、一部のフルスクリーンのゲームや動画もフィルタなしで表示されることがあります。

設定は `~/.config/glassdeck/config.json` に保存され、`corner_size`、`accent`、`show_dwell_indicator` も含まれます。

リソース使用量：メモリ約 60〜75 MB、アイドル時の CPU はほぼ 0%。

### Displays

外部モニターやプロジェクターをつないだときに使います（Windows の Win+P と同じ）。**Displays** タイル（または *Display* の **›**）をクリックして選びます。

- **Laptop Screen Only**：ほかの画面をオフにします。
- **Duplicate**：すべての画面に同じ内容を、共通で使える最大の解像度で表示します。プレゼン向けです。
- **Extend**：もう一つの画面をノートパソコンの右側に広がるデスクトップとして使います。
- **Second Screen Only**：ノートパソコンの画面をオフにします。

その後 Cinnamon が *Keep these display settings?* と確認します。答えないと数秒で元に戻るので、映らないプロジェクターで操作できなくなることはありません。選択はモニターごとに記憶されます。配置や解像度の変更は、ページ下部の **Display Settings…** から行えます。

## 5. ブラウザ拡張機能：再生中のタブへ移動

> **現在は非表示です。** 既定では、Now Playing をクリックするとブラウザのウィンドウが前面に出るだけです。以下の機能を試すには、GlassDeck を `GLASSDECK_EXPERIMENTAL=1` で起動してください。

Now Playing をクリックすると再生中のアプリが前面に出ます。ブラウザの場合、**GlassDeck Media Bridge** 拡張機能があれば、正しいタブ（例：再生中の YouTube タブ）に切り替えられます。Chrome、Brave などの Chromium 系ブラウザで動作します。

**仕組み：**

- GlassDeck が `127.0.0.1:47819` で WebSocket サーバーを起動します。
- 拡張機能がそこに接続します。正しい拡張機能 ID 以外からの接続は拒否されるため、Web ページからは利用できません。
- Now Playing をクリックすると、GlassDeck が曲名を拡張機能に送り、拡張機能がそのタブを探して切り替え、GlassDeck がブラウザのウィンドウを前面に出します。
- 通常の「ネイティブメッセージング」が使えない Flatpak 版 Brave でも、ネットワークアクセスがあるので動作します。

**拡張機能のインストール**（ブラウザごとに 1 回）。GlassDeck は拡張機能を `~/.local/share/glassdeck-browser-extension` にコピーします。その後：

1. `chrome://extensions`（または `brave://extensions`）を開きます。
2. **デベロッパーモード**をオンにします。
3. **パッケージ化されていない拡張機能を読み込む**をクリックし、そのフォルダを選びます。ファイル選択画面で `Ctrl+L` を押してパスを貼り付けます。

**Flatpak 版 Brave** の場合は、先にそのフォルダへの読み取りを許可してから Brave を再起動します。

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

接続は `glassdeck --extension`、または **Edit GlassDeck…** の *Browser tab switching* で確認できます。

## 6. パネルの Wi‑Fi・サウンド・Bluetooth アプレットの置き換え

GlassDeck は Wi‑Fi とサウンドのアプレットの役割をこなせるので、この 2 つは Cinnamon パネルから削除できます。バッテリー残量を常に見られるよう、バッテリーアプレットは残しておくと便利です。

Bluetooth については **blueman を削除しないでください**。ペアリングの画面（PIN）とファイル受信を担当しています。すぐに終了するだけの空のスクリプト `~/.local/bin/blueman-tray` でアイコンだけを隠します。blueman のトレイアイコンを置き換えるだけで、バックグラウンドのサービスは動き続けます（`PATH` の先頭に `~/.local/bin` がある必要があります）。

削除する前に、元に戻せるようパネルの設定をバックアップしておいてください（`gsettings get org.cinnamon enabled-applets`）。

## 7. コード構成

```
bin/glassdeck          ランチャー
glassdeck/app.py       Gtk.Application（単一インスタンス）、CLI、ホットコーナー監視、トレイ、caffeine、自動起動
glassdeck/panel.py     パネルウィンドウ：cairo による描画、Wi‑Fi/Bluetooth/Sound/Settings ページ、グラブと終了処理
glassdeck/widgets.py   macOS 風のコントロール（タイル、丸ボタン、スライダー、セグメント）
glassdeck/style.py     素材 × 外観ごとに生成する CSS
glassdeck/live.py      イベントによるライブ更新（pactl、nmcli、rfkill、D-Bus、gsettings）
glassdeck/backends.py  システム連携：nmcli、bluetoothctl、rfkill、pactl、gsettings、Cinnamon と UPower の D-Bus、MPRIS
glassdeck/bridge.py    ブラウザ拡張機能用の WebSocket サーバー
browser-extension/     「GlassDeck Media Bridge」拡張機能（Chrome/Brave、MV3）
experimental/          保留中のコード：Transparent、スナップショットぼかし
```

**制限事項：**

- X11 のみ対応です。Cinnamon は既定で X11 を使います。Wayland では画面全体のポインタ位置を読み取れません。

## 8. フィードバック募集

**作者の環境では動作確認済み。さらに報告を歓迎します。** 他のハードウェアでの報告がとても役立ちます。

- Bluetooth デバイスの接続／切断、*Other Devices* からの新しいデバイスのペアリング
- パスワード付きの新しい Wi‑Fi ネットワークへの接続

**未テスト。** 実装済みですが、実機ではまだ試していません。

- VPN と Ethernet の接続／切断（Wi‑Fi ページ）
- Bluetooth デバイスのバッテリー残量（BlueZ `Battery1`）

**特に募集：色覚特性のある方。** Red–Green や Blue–Yellow フィルタで色が見分けやすくなりましたか？どの種類と強さが合いましたか？

試した内容と結果を添えて [Issue を作成](https://github.com/papersciencemind-maker/glassdeck/issues)してください。

## 9. ライセンス

MIT — [LICENSE](LICENSE) を参照してください。
