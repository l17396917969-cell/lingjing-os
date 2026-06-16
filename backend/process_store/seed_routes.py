"""Seed default process routes for the 5 products."""

from store import ProcessStore

store = ProcessStore()

ROUTES = {
    "PCB-X100": [
        {"seq": 10, "name": "SMT贴片", "duration_min": 45, "skill_required": "SMT操作员", "tooling": "贴片机", "description": "表面贴装元器件焊接"},
        {"seq": 20, "name": "回流焊接", "duration_min": 15, "skill_required": "焊接操作员", "tooling": "回流焊炉", "description": "回流焊接固化"},
        {"seq": 30, "name": "DIP插件", "duration_min": 30, "skill_required": "插件工", "tooling": "插件工位", "description": "通孔元器件插装"},
        {"seq": 40, "name": "波峰焊", "duration_min": 10, "skill_required": "焊接操作员", "tooling": "波峰焊机", "description": "通孔元器件焊接"},
        {"seq": 50, "name": "AOI检测", "duration_min": 5, "skill_required": "质检员", "tooling": "AOI检测机", "description": "自动光学检测"},
        {"seq": 60, "name": "功能测试", "duration_min": 20, "skill_required": "测试工程师", "tooling": "测试治具", "description": "板级功能测试"},
        {"seq": 70, "name": "包装入库", "duration_min": 10, "skill_required": "仓管员", "tooling": "包装台", "description": "成品包装和入库"},
    ],
    "PCB-X200": [
        {"seq": 10, "name": "SMT贴片", "duration_min": 50, "skill_required": "SMT操作员", "tooling": "贴片机", "description": "IoT传感器板贴装"},
        {"seq": 20, "name": "回流焊接", "duration_min": 15, "skill_required": "焊接操作员", "tooling": "回流焊炉", "description": "回流焊接"},
        {"seq": 30, "name": "传感器校准", "duration_min": 25, "skill_required": "校准工程师", "tooling": "校准台", "description": "传感器精度校准"},
        {"seq": 40, "name": "RF测试", "duration_min": 15, "skill_required": "RF工程师", "tooling": "频谱仪", "description": "无线通信测试"},
        {"seq": 50, "name": "烧录固件", "duration_min": 10, "skill_required": "测试工程师", "tooling": "烧录器", "description": "ESP32固件烧录"},
        {"seq": 60, "name": "整机测试", "duration_min": 20, "skill_required": "测试工程师", "tooling": "测试治具", "description": "联合调试测试"},
        {"seq": 70, "name": "包装入库", "duration_min": 10, "skill_required": "仓管员", "tooling": "包装台", "description": "成品包装入库"},
    ],
    "PCB-X300": [
        {"seq": 10, "name": "SMT贴片", "duration_min": 35, "skill_required": "SMT操作员", "tooling": "贴片机", "description": "电机驱动板贴装"},
        {"seq": 20, "name": "回流焊接", "duration_min": 15, "skill_required": "焊接操作员", "tooling": "回流焊炉", "description": "回流焊接"},
        {"seq": 30, "name": "功率器件安装", "duration_min": 20, "skill_required": "装配工", "tooling": "手工工位", "description": "L298N等功率器件手工安装"},
        {"seq": 40, "name": "散热片安装", "duration_min": 10, "skill_required": "装配工", "tooling": "手工工位", "description": "散热片贴装"},
        {"seq": 50, "name": "电气测试", "duration_min": 15, "skill_required": "测试工程师", "tooling": "电源测试台", "description": "电流/电压/PWM测试"},
        {"seq": 60, "name": "包装入库", "duration_min": 10, "skill_required": "仓管员", "tooling": "包装台", "description": "成品包装入库"},
    ],
    "PCB-X400": [
        {"seq": 10, "name": "SMT贴片", "duration_min": 40, "skill_required": "SMT操作员", "tooling": "贴片机", "description": "电源模块贴装"},
        {"seq": 20, "name": "回流焊接", "duration_min": 15, "skill_required": "焊接操作员", "tooling": "回流焊炉", "description": "回流焊接"},
        {"seq": 30, "name": "电感/变压器安装", "duration_min": 15, "skill_required": "装配工", "tooling": "手工工位", "description": "大型磁性元件安装"},
        {"seq": 40, "name": "高压测试", "duration_min": 10, "skill_required": "安规工程师", "tooling": "耐压测试仪", "description": "绝缘耐压测试"},
        {"seq": 50, "name": "效率测试", "duration_min": 20, "skill_required": "测试工程师", "tooling": "电子负载", "description": "转换效率和纹波测试"},
        {"seq": 60, "name": "老化测试", "duration_min": 120, "skill_required": "测试工程师", "tooling": "老化房", "description": "高温满载老化"},
        {"seq": 70, "name": "包装入库", "duration_min": 10, "skill_required": "仓管员", "tooling": "包装台", "description": "成品包装入库"},
    ],
    "PCB-X500": [
        {"seq": 10, "name": "SMT贴片", "duration_min": 55, "skill_required": "SMT操作员", "tooling": "贴片机", "description": "RF网关板贴装"},
        {"seq": 20, "name": "回流焊接", "duration_min": 15, "skill_required": "焊接操作员", "tooling": "回流焊炉", "description": "回流焊接"},
        {"seq": 30, "name": "RF屏蔽罩安装", "duration_min": 10, "skill_required": "装配工", "tooling": "手工工位", "description": "射频屏蔽罩焊接"},
        {"seq": 40, "name": "天线连接器安装", "duration_min": 10, "skill_required": "装配工", "tooling": "手工工位", "description": "SMA连接器安装"},
        {"seq": 50, "name": "RF性能测试", "duration_min": 25, "skill_required": "RF工程师", "tooling": "网络分析仪", "description": "S参数/频率响应测试"},
        {"seq": 60, "name": "协议测试", "duration_min": 20, "skill_required": "测试工程师", "tooling": "协议分析仪", "description": "BLE/Zigbee/WiFi协议测试"},
        {"seq": 70, "name": "包装入库", "duration_min": 10, "skill_required": "仓管员", "tooling": "包装台", "description": "成品包装入库"},
    ],
}

for product_ref, operations in ROUTES.items():
    result = store.set_route(product_ref, operations)
    print(f"  {product_ref}: {result['operation_count']} operations seeded")

# Seed some alternative parts
ALTERNATIVES = [
    ("IC ATmega328P", "IC ATmega328P TQFP32", 1.0, "同芯片不同封装，可直接替换"),
    ("Capacitor 100nF 0402", "Capacitor 100nF", 1.0, "容值相同，封装兼容"),
    ("Resistor 10kΩ 0402 1%", "Resistor 10kΩ 0603", 1.0, "阻值相同，0603封装可兼容0402焊盘"),
]

for orig, alt, ratio, notes in ALTERNATIVES:
    result = store.set_alternative(orig, alt, ratio, notes)
    print(f"  Alternative: {orig} → {alt}")

print("\nSeed complete!")
