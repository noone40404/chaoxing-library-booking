"""
超星图书馆座位自动预约系统 - Alpha 2版本
新增功能:
- AI模型测试
- 用户配置输入
- 多日期预约
- 时间自动拆分（超过5小时）
"""
import asyncio
import random
import time
import base64
import io
import json
import os
import requests
from datetime import datetime, timedelta
from playwright.async_api import async_playwright, Page, Browser
import google.generativeai as genai
from PIL import Image


# ==================== 全局配置区域 ====================
# 代理配置
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7897"

# 用户账号配置
USERNAME = ""
PASSWORD = ""

GEMINI_API_KEYS = [
    "",
    ""
]
GEMINI_MODEL_NAME = "gemini-3-flash-preview"

# 验证码配置
MAX_CAPTCHA_RETRIES = 5  # 验证码最大重试次数

# 图书馆配置
ROOM_ID = ""
SEAT_NUM = ""

# 预约时间配置（格式: "HH:MM"）
START_TIME = "20:00"  # 起始时间，例如 "08:30"
END_TIME = "20:30"    # 结束时间，例如 "17:30"

# 图书馆开放时间常数
LIBRARY_OPEN_TIME = "08:30"
LIBRARY_CLOSE_TIME = "22:00"

# 学习通固定的单次预约最大时长（小时），超过此时长将自动拆分
MAX_BOOKING_HOURS = 5

# =====================================================


def test_gemini_model(api_key, timeout=10):
    """
    测试Gemini模型是否可用
    :param api_key: Gemini API Key
    :param timeout: 超时时间（秒）
    :return: (成功状态, 可用模型列表, 错误信息)
    """
    print("\n" + "=" * 70)
    print("【AI模型测试】正在检查Gemini API连接...")
    print("=" * 70)
    
    try:
        genai.configure(api_key=api_key)
        
        # 列出可用模型
        print("正在获取可用模型列表...")
        available_models = []
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                available_models.append(m.name)
                print(f"   发现可用模型: {m.name}")
        
        if not available_models:
            return False, [], "未找到支持generateContent的模型"
        
        # 测试模型响应
        print("\n正在测试模型响应（超时: {}秒）...".format(timeout))
        model = genai.GenerativeModel(GEMINI_MODEL_NAME)
        response = model.generate_content(
            "请回复'测试成功'", 
            request_options={"timeout": timeout}
        )
        
        result_text = response.text.strip()
        print(f"   收到响应: {result_text[:50]}")
        
        print("\n" + "=" * 70)
        print("AI模型测试通过！")
        print("=" * 70)
        return True, available_models, None
        
    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        print("\n" + "=" * 70)
        print("AI模型测试失败！")
        print(f"   错误: {error_msg}")
        print("=" * 70)
        return False, [], error_msg


def get_user_config():
    """
    获取用户配置（如果全局变量为空则要求输入）
    :return: (room_id, seat_num)
    """
    print("\n" + "=" * 70)
    print("【配置检查】")
    print("=" * 70)
    
    # 检查房间ID
    room_id = ROOM_ID
    if not room_id or room_id.strip() == "":
        print("\n 未配置房间ID")
        room_id = input("请输入图书馆房间ID（例如: 4019）: ").strip()
    else:
        print(f"房间ID: {room_id}")
    
    # 检查座位号
    seat_num = SEAT_NUM
    if not seat_num or seat_num.strip() == "":
        print("\n 未配置座位号")
        seat_num = input("请输入座位号（例如: 072）: ").strip()
    else:
        print(f"座位号: {seat_num}")
    
    print("=" * 70)
    return room_id, seat_num


def get_booking_dates():
    """
    获取用户要预约的日期
    :return: 日期列表（字符串格式 YYYY-MM-DD）
    """
    print("\n" + "=" * 70)
    print("【日期选择】")
    print("=" * 70)
    
    # 获取今天、明天、后天的日期
    today = datetime.now()
    tomorrow = today + timedelta(days=1)
    day_after_tomorrow = today + timedelta(days=2)
    
    print(f"\n根据图书馆规定，可预约接下来3天:")
    print(f"  1. 今天    {today.strftime('%Y-%m-%d')} ({today.strftime('%A')})")
    print(f"  2. 明天    {tomorrow.strftime('%Y-%m-%d')} ({tomorrow.strftime('%A')})")
    print(f"  3. 后天    {day_after_tomorrow.strftime('%Y-%m-%d')} ({day_after_tomorrow.strftime('%A')})")
    print(f"  4. 全部三天")
    
    while True:
        choice = input("\n请选择要预约的日期（输入数字1-4）: ").strip()
        
        if choice == "1":
            dates = [today.strftime('%Y-%m-%d')]
            print(f"已选择: 今天 {dates[0]}")
            break
        elif choice == "2":
            dates = [tomorrow.strftime('%Y-%m-%d')]
            print(f"已选择: 明天 {dates[0]}")
            break
        elif choice == "3":
            dates = [day_after_tomorrow.strftime('%Y-%m-%d')]
            print(f"已选择: 后天 {dates[0]}")
            break
        elif choice == "4":
            dates = [
                today.strftime('%Y-%m-%d'),
                tomorrow.strftime('%Y-%m-%d'),
                day_after_tomorrow.strftime('%Y-%m-%d')
            ]
            print(f"已选择: 全部三天")
            for d in dates:
                print(f"   - {d}")
            break
        else:
            print("无效输入，请输入1-4之间的数字")
    
    print("=" * 70)
    return dates


def get_booking_times():
    """
    获取用户要预约的起始和终止时间
    :return: (start_time, end_time) 格式为 "HH:MM"
    """
    print("\n" + "=" * 70)
    print("【时间设置】")
    print("=" * 70)
    
    # 检查全局配置是否已设置
    if START_TIME and END_TIME:
        print(f"\n使用配置的时间段: {START_TIME} - {END_TIME}")
        
        # 验证配置的时间是否有效
        try:
            # 解析开放时间
            open_hour, open_min = map(int, LIBRARY_OPEN_TIME.split(':'))
            close_hour, close_min = map(int, LIBRARY_CLOSE_TIME.split(':'))
            open_total_min = open_hour * 60 + open_min
            close_total_min = close_hour * 60 + close_min
            
            # 解析配置的时间
            start_hour, start_min = map(int, START_TIME.split(':'))
            end_hour, end_min = map(int, END_TIME.split(':'))
            start_total_min = start_hour * 60 + start_min
            end_total_min = end_hour * 60 + end_min
            
            # 验证时间有效性
            if start_total_min < open_total_min or start_total_min >= close_total_min:
                raise ValueError(f"起始时间 {START_TIME} 超出开放时间范围")
            if end_total_min > close_total_min or end_total_min <= open_total_min:
                raise ValueError(f"终止时间 {END_TIME} 超出开放时间范围")
            if end_total_min <= start_total_min:
                raise ValueError(f"终止时间 {END_TIME} 必须晚于起始时间 {START_TIME}")
            
            # 计算时长
            duration_hours = (end_total_min - start_total_min) / 60
            print(f"   时长: {duration_hours:.1f} 小时")
            
            if duration_hours > MAX_BOOKING_HOURS:
                print(f" 注意: 时长超过{MAX_BOOKING_HOURS}小时，将自动拆分为多次预约")
            
            print("=" * 70)
            return START_TIME, END_TIME
            
        except Exception as e:
            print(f"\n 配置的时间无效: {e}")
            print("   将改为手动输入")
    
    print(f"\n图书馆开放时间: {LIBRARY_OPEN_TIME} - {LIBRARY_CLOSE_TIME}")
    print("请输入预约时间（格式: HH:MM，例如 08:30）")
    
    # 解析开放时间
    open_hour, open_min = map(int, LIBRARY_OPEN_TIME.split(':'))
    close_hour, close_min = map(int, LIBRARY_CLOSE_TIME.split(':'))
    open_total_min = open_hour * 60 + open_min
    close_total_min = close_hour * 60 + close_min
    
    while True:
        start_time = input("\n起始时间: ").strip()
        
        # 验证格式
        try:
            start_hour, start_min = map(int, start_time.split(':'))
            start_total_min = start_hour * 60 + start_min
            
            # 检查分钟格式
            if start_min not in [0, 30]:
                print("分钟必须是00或30")
                continue
            
            # 检查是否在开放时间范围内
            if start_total_min < open_total_min:
                print(f"起始时间 {start_time} 早于图书馆开放时间 {LIBRARY_OPEN_TIME}")
                print(f"   请输入 {LIBRARY_OPEN_TIME} 或之后的时间")
                continue
            
            if start_total_min >= close_total_min:
                print(f"起始时间 {start_time} 不能晚于或等于闭馆时间 {LIBRARY_CLOSE_TIME}")
                print(f"   请输入 {LIBRARY_OPEN_TIME} 到 {LIBRARY_CLOSE_TIME} 之间的时间")
                continue
            
            break
        except:
            print("格式错误，请使用 HH:MM 格式（例如 08:30）")
    
    while True:
        end_time = input("终止时间: ").strip()
        
        # 验证格式
        try:
            end_hour, end_min = map(int, end_time.split(':'))
            end_total_min = end_hour * 60 + end_min
            
            # 检查分钟格式
            if end_min not in [0, 30]:
                print("分钟必须是00或30")
                continue
            
            # 检查是否超过闭馆时间
            if end_total_min > close_total_min:
                print(f"终止时间 {end_time} 超过图书馆闭馆时间 {LIBRARY_CLOSE_TIME}")
                print(f"   请输入不晚于 {LIBRARY_CLOSE_TIME} 的时间")
                continue
            
            # 检查是否早于开放时间
            if end_total_min <= open_total_min:
                print(f"终止时间 {end_time} 不能早于或等于开放时间 {LIBRARY_OPEN_TIME}")
                continue
            
            # 检查终止时间是否晚于起始时间
            if end_total_min <= start_total_min:
                print(f"终止时间 {end_time} 必须晚于起始时间 {start_time}")
                continue
            
            break
        except:
            print("格式错误，请使用 HH:MM 格式（例如 17:30）")
    
    print(f"\n已设置时间段: {start_time} - {end_time}")
    
    # 计算时长
    start_total_min = start_hour * 60 + start_min
    end_total_min = end_hour * 60 + end_min
    duration_hours = (end_total_min - start_total_min) / 60
    
    print(f"   时长: {duration_hours:.1f} 小时")
    
    if duration_hours > MAX_BOOKING_HOURS:
        print(f" 注意: 时长超过{MAX_BOOKING_HOURS}小时，将自动拆分为多次预约")
    
    print("=" * 70)
    return start_time, end_time


def split_time_slots(start_time, end_time, max_hours=MAX_BOOKING_HOURS):
    """
    将时间段拆分为多个小于等于max_hours的子时间段
    :param start_time: 起始时间 "HH:MM"
    :param end_time: 终止时间 "HH:MM"
    :param max_hours: 最大时长（小时）
    :return: [(start1, end1), (start2, end2), ...]
    """
    start_hour, start_min = map(int, start_time.split(':'))
    end_hour, end_min = map(int, end_time.split(':'))
    
    start_total_min = start_hour * 60 + start_min
    end_total_min = end_hour * 60 + end_min
    duration_min = end_total_min - start_total_min
    
    # 如果不超过最大时长，直接返回
    if duration_min <= max_hours * 60:
        return [(start_time, end_time)]
    
    # 拆分为多个时间段
    slots = []
    current_min = start_total_min
    max_duration_min = int(max_hours * 60)
    
    while current_min < end_total_min:
        next_min = min(current_min + max_duration_min, end_total_min)
        
        # 转换回 HH:MM 格式
        start_h = current_min // 60
        start_m = current_min % 60
        end_h = next_min // 60
        end_m = next_min % 60
        
        slot_start = f"{start_h:02d}:{start_m:02d}"
        slot_end = f"{end_h:02d}:{end_m:02d}"
        
        slots.append((slot_start, slot_end))
        current_min = next_min
    
    print(f"\n 时间段已拆分为 {len(slots)} 次预约:")
    for i, (s, e) in enumerate(slots, 1):
        print(f"   {i}. {s} - {e}")
    
    return slots


def time_to_minutes(time_str):
    """
    将时间字符串转换为分钟数
    :param time_str: "HH:MM" 格式
    :return: 从00:00开始的分钟数
    """
    hour, minute = map(int, time_str.split(':'))
    return hour * 60 + minute


def minutes_to_time(minutes):
    """
    将分钟数转换为时间字符串
    :param minutes: 从00:00开始的分钟数
    :return: "HH:MM" 格式
    """
    hour = minutes // 60
    minute = minutes % 60
    return f"{hour:02d}:{minute:02d}"


def timestamp_to_time(timestamp):
    """
    将时间戳转换为 HH:MM 格式
    :param timestamp: 毫秒级时间戳（需要去掉末尾3个0）
    :return: "HH:MM" 格式
    """
    # 去掉末尾3个0，然后转换为秒级时间戳
    timestamp_sec = timestamp // 1000
    dt = datetime.fromtimestamp(timestamp_sec)
    time_str = dt.strftime('%H:%M')
    
    # 调试信息
    # print(f"      [时间戳转换] {timestamp} → {timestamp_sec}秒 → {dt} → {time_str}")
    
    return time_str


def calculate_free_time_slots(requested_start, requested_end, occupied_slots):
    """
    计算空闲时间段（请求时间段减去已占用时间段）
    :param requested_start: 请求的开始时间 "HH:MM"
    :param requested_end: 请求的结束时间 "HH:MM"
    :param occupied_slots: 已占用的时间段列表 [(start1, end1), (start2, end2), ...]
    :return: 空闲时间段列表 [(start1, end1), (start2, end2), ...]
    """
    print(f"\n开始计算空闲时间段:")
    print(f"   请求时间: {requested_start} - {requested_end}")
    print(f"   占用时段数: {len(occupied_slots)}")
    
    # 转换为分钟数
    req_start_min = time_to_minutes(requested_start)
    req_end_min = time_to_minutes(requested_end)
    print(f"   请求时间(分钟): {req_start_min} - {req_end_min}")
    
    # 转换已占用时间段为分钟数并排序
    occupied_ranges = []
    for idx, (start, end) in enumerate(occupied_slots, 1):
        start_min = time_to_minutes(start)
        end_min = time_to_minutes(end)
        occupied_ranges.append((start_min, end_min))
        print(f"   占用{idx}: {start} - {end} → {start_min} - {end_min} 分钟")
    
    # 按开始时间排序
    occupied_ranges.sort()
    print(f"\n   排序后的占用时段(分钟): {occupied_ranges}")
    
    # 合并重叠的已占用时间段
    merged_occupied = []
    for start, end in occupied_ranges:
        if merged_occupied and start <= merged_occupied[-1][1]:
            # 重叠，合并
            old_end = merged_occupied[-1][1]
            new_end = max(old_end, end)
            merged_occupied[-1] = (merged_occupied[-1][0], new_end)
            print(f"   合并: ({start}, {end}) 与前一段重叠，更新为 {merged_occupied[-1]}")
        else:
            merged_occupied.append((start, end))
            print(f"   添加: ({start}, {end})")
    
    print(f"\n   合并后的占用时段: {merged_occupied}")
    
    # 计算空闲时间段
    free_slots = []
    current_start = req_start_min
    print(f"\n   开始扫描空闲时段，起始位置: {current_start} 分钟")
    
    for idx, (occ_start, occ_end) in enumerate(merged_occupied, 1):
        print(f"\n   处理占用段{idx}: {occ_start} - {occ_end}")
        
        # 如果占用时间段在请求范围之前，跳过
        if occ_end <= req_start_min:
            print(f"      → 在请求范围之前，跳过")
            continue
        
        # 如果占用时间段在请求范围之后，结束
        if occ_start >= req_end_min:
            print(f"      → 在请求范围之后，结束扫描")
            break
        
        # 如果有空闲时间段
        if current_start < occ_start:
            free_end = min(occ_start, req_end_min)
            free_slot = (minutes_to_time(current_start), minutes_to_time(free_end))
            free_slots.append(free_slot)
            print(f"      → 发现空闲: {current_start} - {free_end} → {free_slot}")
        else:
            print(f"      → 无空闲 (current_start={current_start} >= occ_start={occ_start})")
        
        # 更新当前开始时间
        old_start = current_start
        current_start = max(current_start, occ_end)
        print(f"      → 更新指针: {old_start} → {current_start}")
    
    # 添加最后一个空闲时间段
    if current_start < req_end_min:
        free_slot = (minutes_to_time(current_start), minutes_to_time(req_end_min))
        free_slots.append(free_slot)
        print(f"\n   添加尾部空闲: {current_start} - {req_end_min} → {free_slot}")
    else:
        print(f"\n   无尾部空闲 (current_start={current_start} >= req_end_min={req_end_min})")
    
    print(f"\n计算完成，找到 {len(free_slots)} 个空闲时段:")
    for idx, (start, end) in enumerate(free_slots, 1):
        duration_min = time_to_minutes(end) - time_to_minutes(start)
        print(f"   {idx}. {start} - {end} ({duration_min}分钟)")
    
    return free_slots


class SeatBookingAutomation:
    def __init__(self, 
                 username, 
                 password,
                 gemini_api_keys,
                 headless=False,
                 keep_open_on_error=True):
        """
        初始化自动预约系统
        """
        self.username = username
        self.password = password
        self.gemini_api_keys = gemini_api_keys if isinstance(gemini_api_keys, list) else [gemini_api_keys]
        self.current_key_index = 0
        self.headless = headless
        self.keep_open_on_error = keep_open_on_error
        self.browser = None
        self.page = None
        self.model = None
        
        # 配置Gemini（尝试所有可用的key直到成功）
        if self.gemini_api_keys:
            configured = False
            for idx, key in enumerate(self.gemini_api_keys):
                if key:
                    self.current_key_index = idx
                    if self._configure_gemini(key):
                        configured = True
                        break
            
            if not configured:
                print("    警告: 所有API Key配置失败，验证码识别将不可用")
    
    def _configure_gemini(self, api_key):
        """配置Gemini模型"""
        try:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel(
                model_name=GEMINI_MODEL_NAME,
                safety_settings={
                    "HARM_CATEGORY_HARASSMENT": "BLOCK_NONE",
                    "HARM_CATEGORY_HATE_SPEECH": "BLOCK_NONE",
                    "HARM_CATEGORY_SEXUALLY_EXPLICIT": "BLOCK_NONE",
                    "HARM_CATEGORY_DANGEROUS_CONTENT": "BLOCK_NONE",
                }
            )
            print(f"   已配置Gemini API Key (索引: {self.current_key_index})")
            return True
        except Exception as e:
            print(f"   Gemini配置失败: {str(e)}")
            return False
    
    def switch_to_next_api_key(self):
        """切换到下一个可用的API Key"""
        if len(self.gemini_api_keys) <= 1:
            print("    没有更多备用API Key")
            return False
        
        self.current_key_index = (self.current_key_index + 1) % len(self.gemini_api_keys)
        next_key = self.gemini_api_keys[self.current_key_index]
        
        print(f"   切换到备用API Key (索引: {self.current_key_index})")
        return self._configure_gemini(next_key)
    
    async def init_browser(self):
        """初始化浏览器"""
        print("\n[初始化] 启动浏览器...")
        playwright = await async_playwright().start()
        
        self.browser = await playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--start-maximized',
                '--force-device-scale-factor=1'
            ]
        )
        
        context = await self.browser.new_context(
            no_viewport=True,
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.6668.71 Safari/537.36'
        )
        
        self.page = await context.new_page()
        print("浏览器启动成功")
    
    async def take_debug_screenshot(self, name="debug"):
        """截图用于调试"""
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{name}_{timestamp}.png"
            await self.page.screenshot(path=filename, full_page=True)
            print(f"已保存截图: {filename}")
            return filename
        except Exception as e:
            print(f"截图失败: {e}")
            return None
    
    async def get_occupied_time_slots(self, room_id, seat_num, day):
        """
        查询座位在指定日期的已占用时间段
        :param room_id: 房间ID
        :param seat_num: 座位号
        :param day: 日期 YYYY-MM-DD
        :return: 已占用的时间段列表 [(start1, end1), (start2, end2), ...] 或 None（查询失败）
        """
        print("\n" + "=" * 70)
        print("[查询] 检查座位占用情况")
        print("=" * 70)
        
        try:
            # 获取浏览器的cookies
            cookies = await self.page.context.cookies()
            cookies_dict = {cookie['name']: cookie['value'] for cookie in cookies}
            
            print(f"请求参数:")
            print(f"   房间ID: {room_id}")
            print(f"   座位号: {seat_num}")
            print(f"   日期: {day}")
            print(f"   Cookies数: {len(cookies_dict)}")
            
            # 构造请求
            url = "https://office.chaoxing.com/data/apps/seat/getusedtimes"
            data = {
                'roomId': room_id,
                'seatNum': seat_num,
                'day': day
            }
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'X-Requested-With': 'XMLHttpRequest',
                'Origin': 'https://office.chaoxing.com',
                'Referer': f'https://office.chaoxing.com/front/third/apps/seat/select?id={room_id}&day={day}&seatNum={seat_num}'
            }
            
            print(f"\n发送HTTP请求:")
            print(f"   URL: {url}")
            print(f"   Method: POST")
            print(f"   Data: {data}")
            
            # 发送请求
            response = requests.post(
                url,
                data=data,
                cookies=cookies_dict,
                headers=headers,
                timeout=10
            )
            
            print(f"\n收到响应:")
            print(f"   状态码: {response.status_code}")
            print(f"   响应头: {dict(response.headers)}")
            print(f"   响应体长度: {len(response.text)} 字节")
            print(f"   响应内容: {response.text[:500]}")
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    print(f"\nJSON解析结果:")
                    print(f"   完整JSON: {json.dumps(result, ensure_ascii=False, indent=2)}")
                except json.JSONDecodeError as je:
                    print(f"\nJSON解析失败: {je}")
                    print(f"   原始响应: {response.text}")
                    return None
                
                if result.get('success'):
                    occupied_timestamps = result.get('data', [])
                    
                    print(f"\nAPI返回成功")
                    print(f"   数据类型: {type(occupied_timestamps)}")
                    print(f"   数据长度: {len(occupied_timestamps) if occupied_timestamps else 0}")
                    print(f"   原始数据: {occupied_timestamps}")
                    
                    if not occupied_timestamps:
                        print("\n该座位当天暂无预约，全天可用")
                        return []
                    
                    # 转换时间戳为时间字符串
                    occupied_slots = []
                    print(f"\n开始转换时间戳:")
                    for idx, time_range in enumerate(occupied_timestamps, 1):
                        print(f"\n   时间段 {idx}:")
                        print(f"      原始数据: {time_range}")
                        print(f"      数据类型: {type(time_range)}")
                        
                        if isinstance(time_range, (list, tuple)) and len(time_range) >= 2:
                            start_ts = time_range[0]
                            end_ts = time_range[1]
                            
                            print(f"      开始时间戳: {start_ts} (类型: {type(start_ts)})")
                            print(f"      结束时间戳: {end_ts} (类型: {type(end_ts)})")
                            
                            # 去掉末尾3个0后转换
                            start_time = timestamp_to_time(start_ts)
                            end_time = timestamp_to_time(end_ts)
                            
                            print(f"      转换结果: {start_time} - {end_time}")
                            
                            occupied_slots.append((start_time, end_time))
                        else:
                            print(f"      数据格式异常，跳过")
                    
                    print(f"\n 该座位已有 {len(occupied_slots)} 个时间段被占用:")
                    for i, (start, end) in enumerate(occupied_slots, 1):
                        print(f"   {i}. {start} - {end}")
                    
                    print("=" * 70)
                    return occupied_slots
                else:
                    print(f"\n查询失败: API返回success=false")
                    print(f"   完整响应: {result}")
                    print("=" * 70)
                    return None
            else:
                print(f"\n查询失败: HTTP {response.status_code}")
                print(f"   响应内容: {response.text}")
                print("=" * 70)
                return None
                
        except Exception as e:
            print(f"\n查询异常: {type(e).__name__}: {str(e)}")
            import traceback
            print("\n详细堆栈:")
            traceback.print_exc()
            print("=" * 70)
            return None
    
    async def login(self):
        """自动登录"""
        print("\n[步骤1/6] 开始登录...")
        
        try:
            await self.page.goto('https://passport2.chaoxing.com/login', wait_until='networkidle')
            print("登录页面加载完成")
            
            await self.page.wait_for_selector('#phone', timeout=10000)
            
            await self.page.fill('#phone', self.username)
            await self.page.fill('#pwd', self.password)
            print(f"已输入账号: {self.username}")
            
            await self.page.click('#loginBtn')
            print("已点击登录按钮")
            
            await self.page.wait_for_timeout(3000)
            
            current_url = self.page.url
            if 'passport2.chaoxing.com/login' not in current_url:
                print("登录成功！")
                return True
            else:
                print("登录失败或需要验证码")
                return False
                
        except Exception as e:
            print(f"登录过程出错: {str(e)}")
            return False
    
    async def navigate_to_booking_page(self, room_id, seat_num, day):
        """导航到座位预约页面"""
        print("\n[步骤2/6] 导航到预约页面...")
        
        booking_url = f"https://office.chaoxing.com/front/third/apps/seat/select?id={room_id}&day={day}&seatNum={seat_num}"
        
        try:
            await self.page.goto(booking_url, wait_until='networkidle')
            print(f"已打开预约页面")
            print(f"   房间ID: {room_id}")
            print(f"   座位号: {seat_num}")
            print(f"   日期: {day}")
            
            print("\n等待预约弹窗出现...")
            await self.page.wait_for_timeout(3000)
            
            return True
            
        except Exception as e:
            print(f"导航失败: {str(e)}")
            return False
    
    async def select_time_slots(self, start_time, end_time):
        """通过点击时间段按钮选择预约时间"""
        print("\n[步骤3/6] 选择预约时间段...")
        print(f"   目标: {start_time} - {end_time}")
        
        try:
            time_cells = await self.page.query_selector_all('li.time_cell')
            print(f"   找到 {len(time_cells)} 个时间段按钮")
            
            if len(time_cells) == 0:
                print("未找到时间段按钮")
                return False
            
            time_slots = []
            for cell in time_cells:
                try:
                    text = await cell.inner_text()
                    text = text.strip()
                    if '-' in text:
                        time_slots.append({'element': cell, 'text': text})
                except:
                    pass
            
            start_slot = None
            end_slot = None
            
            for slot in time_slots:
                slot_start = slot['text'].split('-')[0].strip()
                slot_end = slot['text'].split('-')[1].strip()
                
                if slot_start == start_time:
                    start_slot = slot
                
                if slot_end == end_time:
                    end_slot = slot
            
            if not start_slot:
                print(f" 未找到匹配开始时间 {start_time} 的时间段")
                return False
            
            if not end_slot:
                print(f" 未找到匹配结束时间 {end_time} 的时间段")
                return False
            
            # 检查开始和结束是否是同一个按钮
            if start_slot['text'] == end_slot['text']:
                print(f"   时间段在同一个按钮内: {start_slot['text']}")
                print(f"   只需点击一次")
                await start_slot['element'].click()
                await self.page.wait_for_timeout(500)
            else:
                print(f"   点击开始时间段: {start_slot['text']}")
                await start_slot['element'].click()
                await self.page.wait_for_timeout(500)
                
                print(f"   点击结束时间段: {end_slot['text']}")
                await end_slot['element'].click()
                await self.page.wait_for_timeout(500)
            
            print("已选择时间段")
            return True
            
        except Exception as e:
            print(f"时间段选择失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    async def click_submit_button(self):
        """点击预约提交按钮"""
        print("\n[步骤4/6] 点击提交按钮...")
        
        try:
            submit_button = await self.page.query_selector('span.time_sure')
            
            if submit_button:
                is_visible = await submit_button.is_visible()
                if is_visible:
                    await submit_button.click()
                    print("已点击提交按钮")
                    await self.page.wait_for_timeout(2000)
                    return True
            
            print("未找到提交按钮")
            return False
            
        except Exception as e:
            print(f"点击失败: {str(e)}")
            return False
    
    async def solve_captcha(self):
        """处理验证码"""
        print("\n[步骤5/6] 处理验证码...")
        
        try:
            await self.page.wait_for_timeout(2000)
            
            captcha_img = await self.page.query_selector('img[src*="captcha"], img[src*="icon"], .captcha-image img, .mode-vcode-img')
            
            if not captcha_img:
                print(" 未检测到验证码，可能不需要验证或已经通过")
                return True
            
            await captcha_img.scroll_into_view_if_needed()
            await self.page.wait_for_timeout(500)
            
            img_src = await captcha_img.get_attribute('src')
            print(f"发现验证码图片: {img_src[:80]}...")
            
            print("   正在下载验证码图片...")
            
            if not img_src.startswith('http'):
                if img_src.startswith('//'):
                    img_src = 'https:' + img_src
                elif img_src.startswith('/'):
                    page_url = self.page.url
                    base_url = '/'.join(page_url.split('/')[:3])
                    img_src = base_url + img_src
                else:
                    if img_src.startswith('data:image'):
                        print("   检测到base64编码的图片")
                        img_data = base64.b64decode(img_src.split(',')[1])
                    else:
                        print("    无法识别的图片URL格式，使用截图方式")
                        img_data = await captcha_img.screenshot()
            
            if img_src.startswith('http'):
                try:
                    cookies = await self.page.context.cookies()
                    cookies_dict = {cookie['name']: cookie['value'] for cookie in cookies}
                    
                    response = requests.get(
                        img_src,
                        cookies=cookies_dict,
                        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'},
                        timeout=10
                    )
                    
                    if response.status_code == 200:
                        img_data = response.content
                        print(f"   下载成功 ({len(img_data)} 字节)")
                    else:
                        print(f"    下载失败 (HTTP {response.status_code})，使用截图方式")
                        img_data = await captcha_img.screenshot()
                except Exception as e:
                    print(f"    下载异常: {str(e)}，使用截图方式")
                    img_data = await captcha_img.screenshot()
            
            coordinates = await self.identify_captcha_with_gemini(img_data)
            
            if not coordinates:
                print(" AI识别失败，尝试手动输入")
                coordinates = self.manual_input_coordinates()
            
            if coordinates:
                await self.click_captcha_coordinates(coordinates, captcha_img)
                
                await self.page.wait_for_timeout(2000)
                print("验证码处理完成")
                return True
            else:
                print("无法获取验证码坐标")
                return False
                
        except Exception as e:
            print(f"验证码处理失败: {str(e)}")
            return False
    
    async def identify_captcha_with_gemini(self, img_data):
        """使用Gemini识别验证码（支持API Key失效自动切换）"""
        print("   使用Gemini AI识别验证码...")
        
        if not self.model:
            print("   Gemini模型未初始化")
            return None
        
        # 尝试所有可用的API Key
        for key_attempt in range(len(self.gemini_api_keys)):
            try:
                image = Image.open(io.BytesIO(img_data))
                
                debug_img_path = f"captcha_debug_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                image.save(debug_img_path)
                print(f"   已保存验证码图片: {debug_img_path}")
                
                prompt = """
你是一个精通视觉特征提取的专家。你的任务是识别验证码图中底部参考栏图标在主场景图中的精确坐标。

### 核心识别逻辑：
1. 形状重于颜色：忽略图标的颜色（黑色、白色或灰阶）。主图中的图标可能是参考图标的颜色反转版本（例如：参考图是黑色月亮，主图中可能是白色月亮）。
2. 语义对齐：首先识别参考图标代表的物体名称（如“火箭”、“奖杯”、“月亮”），然后在主图中寻找具备相同几何特征的物体。
3. 空间定位：定位图标的几何中心点。即使图标发生旋转或缩放，也要以物体的中心为准。

### 严格执行规则：
1. 坐标系：原点 (0,0) 为全图左上角。
2. 目标：仅分析底部参考区域第一行的图标。
3. 输出：必须且仅能返回一个 JSON 数组。
4. 顺序：坐标顺序必须与参考图标从左到右的顺序一致。

示例格式：
[{"x": 123, "y": 45}, {"x": 67, "y": 89}, {"x": 210, "y": 150}]
"""
                
                response = self.model.generate_content([prompt, image])
                
                result_text = response.text.strip()
                result_text = result_text.replace('```json', '').replace('```', '').strip()
                
                coordinates = json.loads(result_text)
                
                print(f"   Gemini识别成功，找到 {len(coordinates)} 个点击位置")
                
                # 删除验证码图片文件以节约空间
                if debug_img_path and os.path.exists(debug_img_path):
                    try:
                        os.remove(debug_img_path)
                        print(f"   已删除验证码文件: {debug_img_path}")
                    except Exception as del_e:
                        print(f"   删除文件失败: {del_e}")
                
                return coordinates
                
            except json.JSONDecodeError as e:
                print(f"   JSON解析失败: {str(e)}")
                # 删除验证码图片文件
                if 'debug_img_path' in locals() and debug_img_path and os.path.exists(debug_img_path):
                    try:
                        os.remove(debug_img_path)
                        print(f"   已删除验证码文件: {debug_img_path}")
                    except:
                        pass
                # JSON解析失败不是API Key问题，直接返回
                return None
            except Exception as e:
                error_msg = f"{type(e).__name__}: {str(e)}"
                print(f"   Gemini调用失败: {error_msg}")
                
                # 尝试切换到下一个API Key
                if key_attempt < len(self.gemini_api_keys) - 1:
                    print(f"   尝试切换API Key...")
                    if self.switch_to_next_api_key():
                        print(f"   继续重试 ({key_attempt + 2}/{len(self.gemini_api_keys)})...")
                        continue
                    else:
                        # 删除验证码图片文件
                        if debug_img_path and os.path.exists(debug_img_path):
                            try:
                                os.remove(debug_img_path)
                            except:
                                pass
                        return None
                else:
                    print(f"   已尝试所有API Key，均失败")
                    # 删除验证码图片文件
                    if debug_img_path and os.path.exists(debug_img_path):
                        try:
                            os.remove(debug_img_path)
                        except:
                            pass
                    return None
        
        # 删除验证码图片文件
        if debug_img_path and os.path.exists(debug_img_path):
            try:
                os.remove(debug_img_path)
            except:
                pass
        return None
    
    def manual_input_coordinates(self):
        """手动输入坐标"""
        print("\n   请手动输入验证码点击坐标")
        print("   格式: x1,y1;x2,y2;x3,y3")
        
        try:
            coord_input = input("   坐标: ").strip()
            coordinates = []
            
            for coord_str in coord_input.split(';'):
                x, y = map(int, coord_str.split(','))
                coordinates.append({"x": x, "y": y})
            
            return coordinates
        except:
            print("   坐标格式错误")
            return None
    
    async def click_captcha_coordinates(self, coordinates, captcha_element):
        """点击验证码坐标（使用页面中心点算法修正）"""
        print("   开始点击验证码位置...")
        
        try:
            await captcha_element.scroll_into_view_if_needed()
            await self.page.wait_for_timeout(300)
            
            # 获取验证码图片的原始尺寸和显示尺寸
            natural_width = await captcha_element.evaluate('el => el.naturalWidth')
            natural_height = await captcha_element.evaluate('el => el.naturalHeight')
            
            display_info = await captcha_element.evaluate('''
                (el) => {
                    const rect = el.getBoundingClientRect();
                    return {
                        displayWidth: rect.width,
                        displayHeight: rect.height
                    };
                }
            ''')
            
            # 获取页面中心点
            page_center = await self.page.evaluate('''
                () => {
                    return {
                        x: window.innerWidth / 2,
                        y: window.innerHeight / 2
                    };
                }
            ''')
            
            # 计算缩放比例
            scale_x = display_info['displayWidth'] / natural_width if natural_width > 0 else 1
            scale_y = display_info['displayHeight'] / natural_height if natural_height > 0 else 1
            
            # 计算图片左上角位置（基于页面中心点）
            img_left = page_center['x'] - display_info['displayWidth'] / 2
            img_top = page_center['y'] - display_info['displayHeight'] / 2
            
            print(f"\n   坐标计算信息:")
            print(f"      原始尺寸: {natural_width} x {natural_height}")
            print(f"      显示尺寸: {display_info['displayWidth']:.1f} x {display_info['displayHeight']:.1f}")
            print(f"      页面中心: ({page_center['x']:.1f}, {page_center['y']:.1f})")
            print(f"      图片左上角: ({img_left:.1f}, {img_top:.1f})")
            print(f"      缩放比例: x={scale_x:.3f}, y={scale_y:.3f}")
            
            print(f"\n   开始点击 {len(coordinates)} 个位置:")
            for i, coord in enumerate(coordinates, 1):
                # AI返回的坐标是基于原始图片尺寸的，需要缩放
                scaled_x = coord['x'] * scale_x
                scaled_y = coord['y'] * scale_y
                
                # 最终点击坐标 = 图片左上角 + 缩放后的坐标
                click_x = img_left + scaled_x
                click_y = img_top + scaled_y + (display_info['displayHeight'] /8)  # 神秘调参
                
                print(f"   位置{i}: AI坐标({coord['x']}, {coord['y']}) → 缩放({scaled_x:.1f}, {scaled_y:.1f}) → 屏幕({click_x:.1f}, {click_y:.1f})")
                
                # 添加可视化标记
                await self.page.evaluate('''
                    (coords) => {
                        const marker = document.createElement('div');
                        marker.style.position = 'fixed';
                        marker.style.left = (coords.x - 10) + 'px';
                        marker.style.top = (coords.y - 10) + 'px';
                        marker.style.width = '20px';
                        marker.style.height = '20px';
                        marker.style.backgroundColor = 'red';
                        marker.style.borderRadius = '50%';
                        marker.style.zIndex = '99999';
                        marker.style.pointerEvents = 'none';
                        marker.style.opacity = '0.7';
                        marker.style.border = '2px solid white';
                        document.body.appendChild(marker);
                        setTimeout(() => marker.remove(), 30000);
                    }
                ''', {'x': click_x, 'y': click_y})
                
                await self.page.mouse.click(click_x, click_y)
                await self.page.wait_for_timeout(1500)
            
            await self.page.wait_for_timeout(1000)
            
            return True
            
        except Exception as e:
            print(f"   点击失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    async def wait_for_result(self):
        """等待预约结果"""
        print("\n[步骤6/6] 等待预约结果...")
        
        try:
            await self.page.wait_for_timeout(3000)
            
            success_selectors = [
                'text=预约成功',
                'text=预定成功',
                '.success-msg'
            ]
            
            # 先检查是否成功
            for selector in success_selectors:
                try:
                    element = await self.page.query_selector(selector)
                    if element:
                        print("预约成功！")
                        return 'success'
                except:
                    continue
            
            # 没有成功消息，检查是否出现新的验证码
            captcha_img = await self.page.query_selector('img[src*="captcha"], img[src*="icon"], .captcha-image img, .mode-vcode-img')
            if captcha_img:
                print(" 检测到新验证码，需要重试")
                return 'need_retry'
            
            print(" 无法确定预约结果")
            return 'failed'
            
        except Exception as e:
            print(f"结果检查失败: {str(e)}")
            return 'failed'
    
    async def book_single_time_slot(self, room_id, seat_num, day, start_time, end_time):
        """单次预约流程（不检查占用）"""
        print("\n" + "-" * 70)
        print(f"【执行预约】 {start_time} - {end_time}")
        print("-" * 70)
        
        try:
            if not await self.navigate_to_booking_page(room_id, seat_num, day):
                return False
            
            if not await self.select_time_slots(start_time, end_time):
                return False
            
            if not await self.click_submit_button():
                return False
            
            # 验证码处理和结果检查（最多重试5次）
            max_attempts = MAX_CAPTCHA_RETRIES
            for attempt in range(1, max_attempts + 1):
                print(f"\n[验证码尝试 {attempt}/{max_attempts}]")
                
                # 步骤5: 处理验证码
                if not await self.solve_captcha():
                    print(f"验证码处理失败（尝试 {attempt}/{max_attempts}）")
                    if attempt < max_attempts:
                        print("准备重试...")
                        await self.page.wait_for_timeout(2000)
                        continue
                    else:
                        print("\n已达到最大重试次数，验证码处理失败")
                        return False
                
                # 步骤6: 等待预约结果
                result = await self.wait_for_result()
                
                if result == 'success':
                    print("\n预约成功！")
                    await self.page.wait_for_timeout(2000)
                    return True
                elif result == 'need_retry':
                    print(f" 验证码校验失败（尝试 {attempt}/{max_attempts}）")
                    if attempt < max_attempts:
                        print("检测到新验证码，准备重试...")
                        
                        # 点击刷新按钮获取新的验证码
                        try:
                            refresh_btn = await self.page.query_selector('span.cx_refresh')
                            if refresh_btn:
                                print("   点击验证码刷新按钮...")
                                await refresh_btn.click()
                                await self.page.wait_for_timeout(1500)
                                print("   验证码已刷新")
                            else:
                                print("    未找到刷新按钮")
                        except Exception as refresh_e:
                            print(f"    点击刷新按钮失败: {refresh_e}")
                        
                        await self.page.wait_for_timeout(1000)
                        continue
                    else:
                        print("\n已达到最大重试次数，预约失败")
                        return False
                else:
                    print(f"\n 预约结果未知（尝试 {attempt}/{max_attempts}）")
                    if attempt < max_attempts:
                        print("准备重试...")
                        await self.page.wait_for_timeout(2000)
                        continue
                    else:
                        print("\n已达到最大重试次数，预约失败")
                        return False
            
            return False
            
        except Exception as e:
            print(f"\n预约出错: {str(e)}")
            return False
    
    async def book_seat(self, room_id, seat_num, day, start_time, end_time):
        """
        智能预约流程（带占用检查）
        会自动检查座位占用情况，只预约空闲时间段
        """
        print("\n" + "=" * 70)
        print(f"【预约任务】 日期: {day}, 时间: {start_time} - {end_time}")
        print("=" * 70)
        
        try:
            # 步骤1: 查询已占用时间段
            occupied_slots = await self.get_occupied_time_slots(room_id, seat_num, day)
            
            if occupied_slots is None:
                print("\n 无法查询占用情况，将直接尝试预约")
                # 查询失败，直接预约
                return await self.book_single_time_slot(room_id, seat_num, day, start_time, end_time)
            
            # 步骤2: 计算空闲时间段
            free_slots = calculate_free_time_slots(start_time, end_time, occupied_slots)
            
            if not free_slots:
                print("\n请求的时间段已全部被占用，无法预约")
                print("=" * 70)
                return False
            
            # 步骤3: 显示空闲时间段
            print(f"\n发现 {len(free_slots)} 个空闲时间段:")
            for i, (s, e) in enumerate(free_slots, 1):
                duration_min = time_to_minutes(e) - time_to_minutes(s)
                duration_hours = duration_min / 60
                print(f"   {i}. {s} - {e} ({duration_hours:.1f}小时)")
            
            # 步骤4: 依次预约每个空闲时间段
            success_count = 0
            failed_count = 0
            
            for slot_idx, (slot_start, slot_end) in enumerate(free_slots, 1):
                print(f"\n>>> 预约空闲时段 {slot_idx}/{len(free_slots)}")
                
                result = await self.book_single_time_slot(
                    room_id, seat_num, day, slot_start, slot_end
                )
                
                if result:
                    success_count += 1
                else:
                    failed_count += 1
                
                # 每次预约间隔
                if slot_idx < len(free_slots):
                    await self.page.wait_for_timeout(2000)
            
            # 步骤5: 总结
            print("\n" + "=" * 70)
            print(f"【预约完成】")
            print(f"   空闲时段: {len(free_slots)} 个")
            print(f"   成功: {success_count} 个")
            print(f"   失败: {failed_count} 个")
            print("=" * 70)
            
            return success_count > 0
            
        except Exception as e:
            print(f"\n预约流程出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    async def close(self):
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()


async def main():
    """主函数"""
    print("\n")
    print("╔" + "=" * 68 + "╗")
    print("║" + " " * 15 + "超星图书馆座位自动预约系统 Alpha 2" + " " * 16 + "║")
    print("╚" + "=" * 68 + "╝")
    
    # 步骤1: 测试AI模型（使用第一个API Key）
    success, models, error = test_gemini_model(GEMINI_API_KEYS[0] if GEMINI_API_KEYS else None, timeout=10)
    
    if not success:
        print("\n AI模型测试失败，可能原因:")
        print("   1. 网络连接问题（检查代理设置）")
        print("   2. API密钥无效")
        print("   3. 防火墙拦截")
        print("\n建议:")
        print("   - 检查网络连接")
        print("   - 更换其他AI服务")
        print("   - 使用手动输入验证码模式")
        
        choice = input("\n是否继续（验证码需手动输入）？(y/n): ").strip().lower()
        if choice != 'y':
            print("程序已退出")
            return
    
    # 步骤2: 获取配置
    room_id, seat_num = get_user_config()
    
    # 步骤3: 选择日期
    dates = get_booking_dates()
    
    # 步骤4: 设置时间
    start_time, end_time = get_booking_times()
    
    # 步骤5: 拆分时间段（如果超过5小时）
    time_slots = split_time_slots(start_time, end_time, MAX_BOOKING_HOURS)
    
    # 计算总预约次数
    total_bookings = len(dates) * len(time_slots)
    print(f"\n预约计划:")
    print(f"   日期数: {len(dates)} 天")
    print(f"   每天预约次数: {len(time_slots)} 次")
    print(f"   总计: {total_bookings} 次预约")
    
    input("\n按回车键开始预约...")
    
    # 步骤6: 创建自动预约实例
    booking = SeatBookingAutomation(
        username=USERNAME,
        password=PASSWORD,
        gemini_api_keys=GEMINI_API_KEYS,
        headless=False,
        keep_open_on_error=True
    )
    
    try:
        # 初始化浏览器
        await booking.init_browser()
        
        # 登录（只需登录一次）
        if not await booking.login():
            print("\n登录失败，程序终止")
            return
        
        # 统计结果
        success_count = 0
        failed_count = 0
        
        # 遍历所有日期
        for date_idx, day in enumerate(dates, 1):
            print("\n" + "" * 70)
            print(f"【日期 {date_idx}/{len(dates)}】 {day}")
            print("" * 70)
            
            # 遍历该日期的所有时间段
            for slot_idx, (slot_start, slot_end) in enumerate(time_slots, 1):
                print(f"\n>>> 时间段 {slot_idx}/{len(time_slots)}")
                
                result = await booking.book_seat(
                    room_id=room_id,
                    seat_num=seat_num,
                    day=day,
                    start_time=slot_start,
                    end_time=slot_end
                )
                
                if result:
                    success_count += 1
                else:
                    failed_count += 1
                
                # 每次预约后短暂等待
                await booking.page.wait_for_timeout(2000)
        
        # 最终统计
        print("\n" + "=" * 70)
        print("【预约完成统计】")
        print("=" * 70)
        print(f"成功: {success_count} 次")
        print(f"失败: {failed_count} 次")
        print(f"成功率: {success_count/total_bookings*100:.1f}%")
        print("=" * 70)
        
        if not booking.headless:
            print("\n浏览器将在10秒后关闭...")
            await booking.page.wait_for_timeout(10000)
        
    except Exception as e:
        print(f"\n程序异常: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        await booking.close()
        print("\n浏览器已关闭")


if __name__ == "__main__":
    asyncio.run(main())
