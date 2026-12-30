#!/usr/bin/env bash
# Cài tool tạo video lên VPS Ubuntu. Dán vào terminal (đăng nhập root):
#   bash <(curl -fsSL https://raw.githubusercontent.com/thangtx1106-boop/story-2d-video-tool/claude/project-thread-xqaawd/install.sh)
# Chạy lại lệnh này để cập nhật bản mới (giữ nguyên key và nhân vật). Thêm chữ "key" ở cuối để nhập lại key.
set -Eeuo pipefail

REPO="${REPO:-https://github.com/thangtx1106-boop/story-2d-video-tool.git}"
BRANCH="claude/project-thread-v6yrct"   # dùng khi nhánh chính chưa có bản VPS
DIR=/opt/story-video
SVC=story-video
LOG=/var/log/story-video-install.log

say() { printf '\n\033[1;32m>> %s\033[0m\n' "$*" || true; }  # rớt SSH thì in lỗi, không được dừng cả bộ cài
die() { printf '\n\033[1;31mLỖI: %s\033[0m\n' "$*"; exit 1; }
trap 'printf "\n\033[1;31mLỖI ở dòng %s. Chụp màn hình này gửi mình.\033[0m\n" "$LINENO"; tail -n 8 "$LOG" 2>/dev/null' ERR

[ "$(id -u)" = 0 ] || die "Cần đăng nhập bằng root."
command -v apt-get >/dev/null || die "Bộ cài này chỉ dùng cho Ubuntu/Debian."
: >"$LOG"

installed() { [ "$(dpkg-query -W -f='${Status}' "$1" 2>/dev/null)" = "install ok installed" ]; }
# Chạy apt và báo đều đặn đang làm gì. Ubuntu đang tự cập nhật thì chờ, không được dừng nó giữa chừng (dễ hỏng máy).
apt_run() {
  local t0=$SECONDS next=20 pid
  apt-get -o DPkg::Lock::Timeout=3600 "$@" >>"$LOG" 2>&1 &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    sleep 1
    [ $((SECONDS - t0)) -ge "$next" ] || continue
    if tail -n 1 "$LOG" | tr '\r' '\n' | grep -q 'Waiting for cache lock'; then
      echo "   Ubuntu đang tự cập nhật, chờ nó xong rồi cài tiếp ($((SECONDS - t0)) giây). Đừng tắt máy."
    else
      echo "   Vẫn đang cài ($((SECONDS - t0)) giây)..."
    fi
    next=$((next + 30))
  done
  wait "$pid"
}

export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
MISSING=()
for p in ffmpeg git curl ca-certificates python3 python3-venv fonts-dejavu-core fonts-liberation libegl1 libgl1; do
  installed "$p" || MISSING+=("$p")
done
if [ "${#MISSING[@]}" = 0 ]; then
  say "1/4 Phần mềm cần thiết đã có đủ, bỏ qua bước này."
else
  say "1/4 Cài phần mềm còn thiếu: ${MISSING[*]} (thường 1-5 phút)..."
  apt_run update || true   # không làm mới được danh sách thì vẫn thử cài
  apt_run install -y "${MISSING[@]}"
fi
if ! installed tesseract-ocr-vie; then   # đọc chữ trong ảnh chụp mô tả sản phẩm (mục Bán hàng)
  say "Cài bộ đọc chữ tiếng Việt..."
  apt_run update || true
  apt_run install -y tesseract-ocr tesseract-ocr-vie || echo "   Chưa cài được bộ đọc chữ, các phần khác vẫn dùng bình thường."
fi
FONT=/usr/share/fonts/truetype/bvp/BeVietnamPro-ExtraBold.ttf
if [ ! -s "$FONT" ]; then
  mkdir -p "$(dirname "$FONT")"
  curl -fsSL -o "$FONT" https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/BeVietnamPro-ExtraBold.ttf \
    2>>"$LOG" || rm -f "$FONT"   # thiếu thì dùng font DejaVu
fi

say "2/4 Tải tool..."
id "$SVC" >/dev/null 2>&1 || useradd --system --home-dir "$DIR" --shell /usr/sbin/nologin "$SVC"
mkdir -p "$DIR/data"
rm -rf "$DIR/app.new"
git clone -q --depth 1 "$REPO" "$DIR/app.new" 2>>"$LOG"
if [ ! -f "$DIR/app.new/vps_bot.py" ]; then
  rm -rf "$DIR/app.new"
  git clone -q --depth 1 -b "$BRANCH" "$REPO" "$DIR/app.new" 2>>"$LOG"
fi
[ -x "$DIR/venv/bin/pip" ] || python3 -m venv "$DIR/venv" >>"$LOG" 2>&1
"$DIR/venv/bin/pip" install -q --upgrade pip >>"$LOG" 2>&1
"$DIR/venv/bin/pip" install -q --upgrade -r "$DIR/app.new/requirements-vps.txt" >>"$LOG" 2>&1

say "3/4 Key (bot cũ vẫn chạy tới khi xong bước này)"
chown -R "$SVC:$SVC" "$DIR/data"
chmod 700 "$DIR/data"
rc=0
(cd "$DIR/app.new" && runuser -u "$SVC" -- env HOME="$DIR/data" DATA_DIR="$DIR/data" PYTHONDONTWRITEBYTECODE=1 \
  "$DIR/venv/bin/python" vps_bot.py setup "$@") || rc=$?
[ "$rc" = 0 ] || [ "$rc" = 2 ] || die "Chưa nhập xong key. Dán lại lệnh cài để làm tiếp."

say "4/4 Bật tool (tự chạy lại khi VPS khởi động)"
# Từ đây tới lúc bật lại không phụ thuộc cửa sổ terminal: điện thoại chuyển sang app khác làm rớt SSH thì vẫn chạy nốt
trap '' HUP PIPE
TUN="$SVC-tunnel"
same_tunnel=0   # đường hầm không đổi thì để nguyên đang chạy, địa chỉ app giữ như cũ
cmp -s "$DIR/app/vps_tunnel.py" "$DIR/app.new/vps_tunnel.py" && systemctl is-active --quiet "$TUN" && same_tunnel=1
systemctl stop "$SVC" 2>/dev/null || true
rm -rf "$DIR/app"
mv "$DIR/app.new" "$DIR/app"
cat >"/etc/systemd/system/$SVC.service" <<UNIT
[Unit]
Description=Tool tao video 2D (bot Telegram)
After=network-online.target
Wants=network-online.target

[Service]
User=$SVC
WorkingDirectory=$DIR/app
Environment=HOME=$DIR/data DATA_DIR=$DIR/data PYTHONDONTWRITEBYTECODE=1 TUNNEL_SERVICE=1
ExecStart=$DIR/venv/bin/python vps_bot.py
Restart=always
RestartSec=10
OOMPolicy=continue
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$DIR/data

[Install]
WantedBy=multi-user.target
UNIT
cat >"/etc/systemd/system/$TUN.service" <<UNIT
[Unit]
Description=Duong ham cho giao dien web cua tool video
After=network-online.target
Wants=network-online.target

[Service]
User=$SVC
WorkingDirectory=$DIR/data
Environment=HOME=$DIR/data DATA_DIR=$DIR/data PYTHONDONTWRITEBYTECODE=1
ExecStart=$DIR/venv/bin/python $DIR/app/vps_tunnel.py
Restart=always
RestartSec=10
AmbientCapabilities=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$DIR/data

[Install]
WantedBy=multi-user.target
UNIT
# Địa chỉ cố định của app đi thẳng vào cổng 443; tường lửa của Ubuntu đang bật thì mở cổng đó
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q '^Status: active'; then
  ufw allow 443/tcp >>"$LOG" 2>&1 || true
fi
systemctl daemon-reload >>"$LOG" 2>&1
systemctl enable "$SVC" "$TUN" >>"$LOG" 2>&1
systemctl restart "$SVC" >>"$LOG" 2>&1
[ "$same_tunnel" = 1 ] || systemctl restart "$TUN" >>"$LOG" 2>&1
sleep 4
systemctl is-active --quiet "$SVC" || { journalctl -u "$SVC" -n 15 --no-pager; die "Tool chưa chạy được. Chụp màn hình này gửi mình."; }

echo "   Đang xin địa chỉ cố định cho app (tối đa 90 giây)..."
DIRECT=""
for _ in $(seq 30); do
  DIRECT="$(grep -oE '"direct": "https://[^"]+' "$DIR/data/tunnel.json" 2>/dev/null || true)"
  [ -z "$DIRECT" ] || break
  sleep 3
done
if [ -n "$DIRECT" ]; then
  echo "   App đã có địa chỉ cố định. Mở Telegram, bấm nút Mở app mới nhất."
else
  printf '\n\033[1;33mApp chưa có địa chỉ cố định (thường do nhà bán VPS chặn cổng 443), tạm dùng đường dự phòng. Chụp màn hình này gửi mình.\033[0m\n'
fi

if [ "$rc" = 2 ]; then
  printf '\n\033[1;33mCài xong nhưng có key bị LỖI ở trên. Chụp màn hình gửi mình.\033[0m\n'
else
  say "XONG! Mở Telegram, nhắn ý tưởng video cho bot là được."
fi
