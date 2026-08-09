import re


brand_keywords = {
    # 手机 / 电脑
    "apple": "苹果", "iphone": "苹果", "macbook": "苹果", "ipad": "苹果",
    "苹果": "苹果",
    "huawei": "华为", "matebook": "华为", "matepad": "华为",
    "华为": "华为",
    "honor": "荣耀", "荣耀": "荣耀",
    "xiaomi": "小米", "redmi": "红米",
    "小米": "小米", "红米": "红米",
    "lenovo": "联想", "thinkpad": "ThinkPad", "thinkbook": "联想",
    "联想": "联想",
    "hp": "惠普", "hewlett": "惠普", "hewlett packard": "惠普", "惠普": "惠普",
    "dell": "戴尔", "戴尔": "戴尔",
    "asus": "华硕", "rog": "华硕", "华硕": "华硕",
    "acer": "宏碁", "宏碁": "宏碁",
    "msi": "微星", "微星": "微星",
    "razer": "雷蛇", "雷蛇": "雷蛇",
    "samsung": "三星", "三星": "三星",
    # 手机品牌
    "oppo": "OPPO", "vivo": "vivo", "oneplus": "一加", "meizu": "魅族",
    "一加": "一加", "魅族": "魅族",
    "realme": "真我", "iqoo": "iQOO", "nubia": "努比亚",
    "真我": "真我", "努比亚": "努比亚",
    "zte": "中兴", "coolpad": "酷派",
    "中兴": "中兴", "酷派": "酷派",
    "nokia": "诺基亚", "google": "谷歌", "motorola": "摩托罗拉", "pixel": "谷歌",
    "诺基亚": "诺基亚", "谷歌": "谷歌", "摩托罗拉": "摩托罗拉",
    "transsion": "传音", "infinix": "Infinix", "tecno": "Tecno", "传音": "传音",
    "nothing": "Nothing", "nothing phone": "Nothing",
    # 耳机/音频
    "sony": "索尼", "索尼": "索尼",
    "sennheiser": "森海塞尔", "森海塞尔": "森海塞尔",
    "bose": "Bose", "beats": "Beats",
    "jbl": "JBL", "edifier": "漫步者", "漫步者": "漫步者",
    "skullcandy": "Skullcandy", "marshall": "马歇尔", "马歇尔": "马歇尔",
    "philips": "飞利浦", "飞利浦": "飞利浦",
    "b&o": "B&O", "bang": "B&O",
    "anker": "安克", "安克": "安克",
    "audio-technica": "铁三角", "铁三角": "铁三角",
    "akg": "AKG", "shure": "舒尔", "舒尔": "舒尔",
    "beyerdynamic": "拜亚动力", "拜亚动力": "拜亚动力",
    # 智能设备
    "xiaodu": "小度", "小度": "小度",
    "amazfit": "华米", "华米": "华米",
    "garmin": "佳明", "佳明": "佳明",
    "fitbit": "Fitbit",
    # 家电/其他
    "dyson": "戴森", "戴森": "戴森",
    "midea": "美的", "美的": "美的",
    "gree": "格力", "格力": "格力",
    "haier": "海尔", "海尔": "海尔",
    "tcl": "TCL", "skyworth": "创维", "创维": "创维",
    "hisense": "海信", "海信": "海信",
    "changhong": "长虹", "长虹": "长虹",
    "konka": "康佳", "康佳": "康佳",
    "supor": "苏泊尔", "苏泊尔": "苏泊尔",
    "joyoung": "九阳", "九阳": "九阳",
    "ecovacs": "科沃斯", "科沃斯": "科沃斯",
    "roborock": "石头", "石头": "石头",
    "dreame": "追觅", "追觅": "追觅",
}

categories = [
    "手机", "笔记本电脑", "耳机", "智能手表", "平板电脑",
    "电视", "冰箱", "洗衣机", "空调", "电饭煲",
    "扫地机器人", "空气炸锅", "微波炉", "烤箱", "电风扇",
    "音箱", "键盘", "鼠标", "显示器", "打印机",
    "显卡", "主板", "内存", "硬盘", "电源",
    "路由器", "交换机", "摄像头", "门锁", "灯具",
    "服装", "鞋靴", "箱包", "化妆品", "食品",
]

shop_suffix = [
    "旗舰店", "专卖店", "专营店", "官方旗舰店", "官方店",
    "直营店", "企业店", "品牌店", "自营店", "工厂店",
]


def detect_category(name: str, keyword: str = "") -> str:
    if keyword:
        return keyword
    for cat in categories:
        if cat in name:
            return cat
    return "其他"


def clean_shop_name(shop: str) -> str:
    t = str(shop or "").strip()
    for suf in shop_suffix:
        if t.endswith(suf):
            t = t[:-len(suf)]
            break
    return t.strip() or "未知品牌"


def detect_brand(name: str, shop: str = "") -> str:
    n = (str(name or "") + " " + str(shop or "")).lower()
    for k, v in brand_keywords.items():
        if k in n:
            return v
    cs = clean_shop_name(shop)
    if cs and cs != "未知品牌":
        return cs
    toks = re.findall(r"[A-Za-z]+|[一-鿿]{2,}", str(name or ""))
    return toks[0] if toks else "未知品牌"
