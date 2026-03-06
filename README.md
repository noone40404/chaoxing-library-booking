# 超星图书馆座位自动预约系统

基于 Playwright 模拟浏览器和 gemini 识图写的力大砖飞的自动预约

注意其仅支持点选式的验证码（因为我学校只有这种）

## 系统要求

- Python 3.8 或更高版本
- Windows / macOS / Linux
- 稳定的网络连接

## 安装步骤

### 1. 克隆项目

```bash
git clone https://github.com/noone40404/chaoxing-library-booking.git
cd chaoxing-library-booking
```

### 2. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 3. 安装 Playwright 浏览器

```bash
playwright install chromium
```

## 配置说明

打开 `main.py` 文件，修改以下配置项：

### 必填配置

```python
# 学习通用户账号配置
USERNAME = "你的手机号"
PASSWORD = "你的密码"

# Gemini API Key（用于验证码识别）
GEMINI_API_KEYS = [
    "你的API_KEY_1",
    "你的API_KEY_2"  # 可选的备用 Key
]

# 图书馆配置
ROOM_ID = "4019"      # 图书馆房间 ID
SEAT_NUM = "073"      # 座位号

# 代理设置
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7897"
```

图书馆房间ID和座位号可以通过在预约选座时断网，点右上角-复制链接得到；或对扫码落座的二维码解码得到

### 可选配置

```python
# 预约时间配置（为空则运行时询问）
START_TIME = "08:30"  # 起始时间
END_TIME = "22:00"    # 结束时间

# 图书馆开放时间
LIBRARY_OPEN_TIME = "08:30"
LIBRARY_CLOSE_TIME = "22:00"

# 单次预约最大时长（小时）
MAX_BOOKING_HOURS = 5

# 验证码最大重试次数
MAX_CAPTCHA_RETRIES = 5
```

## 获取 Gemini API Key

1. 访问 [Google AI Studio](https://aistudio.google.com/app/api-keys)
2. 登录 Google 账号
3. 点击 "Create API Key" 创建新的 API Key
4. 复制 API Key 并填入配置文件

## 项目结构

```
chaoxing-seat-booking/
├── main.py           # 主程序文件
├── requirements.txt    # Python 依赖列表
└── README.md          # 项目说明文档
```

## 免责声明

本项目仅供学习交流使用，使用者应遵守学校图书馆的相关规定。作者不对使用本工具产生的任何后果负责。

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request。

## 写在最后面

很蠢的自动预约，没有考虑任何突发情况什么的，懒得改了就这吧