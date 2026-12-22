#!/usr/bin/env python3
"""Bulk-archive DesignKit ``aixio`` folders into the DesignX template catalog.

This is the resumable, catalog-once equivalent of invoking archive_template.py
for tens of thousands of folders.  It keeps the same seven-facet schema, digest,
asset naming, hard-link preservation, metadata, and generated Template Skill.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFile

from archive_template import (
    ASSET_DIGEST_SCHEMA,
    TEMPLATE_SKILL_FILENAME,
    asset_digest,
    asset_names,
    catalog_templates,
    existing_hash,
    facet_values,
    find_or_add,
    load_json,
    make_skill,
    norm,
    preserve_asset,
    slug,
    source_images,
    validate_record,
)
from backfill_visual_facets import aggregate_images, choose_palettes
from taxonomy_rules import retag_metadata
from library_paths import archive_lock, checked_child, configure_utf8, metadata_files, template_directory, template_key


ImageFile.LOAD_TRUNCATED_IMAGES = True

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

INDUSTRY_DOMAINS = {
    "餐饮美食": "Food & Beverage",
    "鞋服箱包": "Fashion & Accessories",
    "教育培训": "Education",
    "美妆护肤": "Beauty & Skincare",
    "休闲娱乐": "Entertainment",
    "美容美业": "Beauty Services",
    "生活百货": "Household Goods",
    "旅游出行": "Travel & Tourism",
    "数码家电": "Consumer Electronics",
    "食品生鲜": "Food & Grocery",
    "母婴亲子": "Parenting & Childcare",
    "家居家装": "Home & Interior",
    "鲜花萌宠": "Flowers & Pets",
    "运动健身": "Sports & Fitness",
    "医疗保健": "Healthcare",
    "房地产物业": "Real Estate",
    "金融保险": "Finance & Insurance",
    "IT互联网": "Internet & Technology",
    "生活服务": "Local Services",
    "工业器械": "Industrial Equipment",
    "政务媒体": "Government & Public Affairs",
    "广告传媒": "Advertising & Media",
}

DOMAIN_TERMS = (
    (("春节", "新春", "过年", "年货节", "龙年", "蛇年", "马年"), "Chinese New Year"),
    (("元旦",), "New Year's Day"),
    (("中秋",), "Mid-Autumn Festival"),
    (("端午",), "Dragon Boat Festival"),
    (("清明",), "Qingming Festival"),
    (("国庆",), "National Day"),
    (("劳动节", "五一"), "Labour Day"),
    (("妇女节", "女神节", "女王节", "三八", "38节"), "Women's Day"),
    (("母亲节",), "Mother's Day"),
    (("父亲节",), "Father's Day"),
    (("情人节", "七夕", "520"), "Valentine's Day"),
    (("圣诞",), "Christmas"),
    (("教师节",), "Teachers' Day"),
    (("护士节",), "Nursing"),
    (("儿童节", "六一"), "Children's Day"),
    (("开学", "迎新"), "Back to School"),
    (("毕业",), "Graduation"),
    (("高考",), "College Entrance Examination"),
    (("生日",), "Birthday"),
    (("婚礼", "结婚", "婚庆"), "Wedding"),
    (("节气", "夏至", "冬至", "立春", "立夏", "立秋", "立冬", "春分", "秋分", "小暑", "大暑", "小寒", "大寒", "惊蛰", "雨水", "谷雨", "白露", "霜降", "小满", "芒种", "处暑", "寒露", "小雪", "大雪"), "Solar Terms"),
    (("口红", "唇膏"), "Lipstick"),
    (("戒指", "项链", "珠宝", "首饰"), "Jewelry"),
    (("墨镜", "眼镜"), "Eyewear"),
    (("耳机",), "Headphones"),
    (("摄像头", "相机"), "Camera"),
    (("香薰", "香氛"), "Home Fragrance"),
    (("活页本", "笔记本", "文具"), "Stationery"),
    (("租房", "租赁住房"), "Housing"),
    (("幼儿园", "启蒙"), "Early Childhood Education"),
    (("护肤", "美妆", "化妆", "美容"), "Beauty & Skincare"),
    (("家居服", "女装", "男装", "童装", "服装", "穿搭", "衣服", "箱包", "鞋"), "Fashion & Accessories"),
    (("咖啡",), "Coffee"),
    (("奶茶", "茶饮"), "Tea Beverage"),
    (("火锅",), "Hot Pot"),
    (("蛋糕", "烘焙", "面包"), "Bakery"),
    (("餐饮", "美食"), "Food & Beverage"),
    (("生鲜", "食品"), "Food & Grocery"),
    (("手机", "数码", "电脑", "家电", "耳机"), "Consumer Electronics"),
    (("母婴", "亲子", "婴儿", "宝宝"), "Parenting & Childcare"),
    (("家居", "家装", "家具"), "Home & Interior"),
    (("宠物", "萌宠", "猫咪", "狗狗", "猫", "狗"), "Pets"),
    (("健身", "运动", "瑜伽"), "Sports & Fitness"),
    (("医疗", "健康", "保健", "医院"), "Healthcare"),
    (("房地产", "房产", "楼盘", "物业"), "Real Estate"),
    (("金融", "保险", "理财"), "Finance & Insurance"),
    (("人工智能", "AI", "科技", "互联网", "数智"), "Internet & Technology"),
    (("旅游", "旅行", "出行", "景点"), "Travel & Tourism"),
    (("招聘", "招募", "求职"), "Recruitment"),
    (("读书", "学习", "教育", "课程", "培训"), "Education"),
    (("摄影", "晒照", "相册", "照片"), "Photography"),
    (("诗歌", "金句", "语录", "摘抄", "句子"), "Literature & Quotes"),
    (("公益",), "Public Welfare"),
)

STYLE_SCORES = {
    "简约": {"Minimal": 8, "Modern": 2},
    "极简": {"Minimal": 10},
    "时尚": {"Modern": 7, "Editorial": 2},
    "实景": {"Photorealistic": 8},
    "插画": {"Flat Vector": 5, "Playful": 3},
    "卡通": {"Playful": 8, "Flat Vector": 2},
    "文艺": {"Editorial": 7},
    "喜庆": {"Playful": 5, "Classic": 3},
    "手绘": {"Hand-drawn": 8},
    "可爱": {"Playful": 8},
    "拼贴": {"Editorial": 8},
    "杂志": {"Editorial": 9},
    "潮酷": {"Modern": 5, "Futuristic": 4},
    "中国风": {"Classic": 8},
    "商务": {"Corporate": 8, "Modern": 2},
    "通用": {"Modern": 4},
    "清新": {"Minimal": 5, "Modern": 3},
    "扁平": {"Flat Vector": 8},
    "3D": {"3D": 9},
    "3d": {"3D": 9},
    "复古": {"Retro": 8},
    "奢华": {"Luxury": 8},
    "酸性": {"Futuristic": 8},
    "科技": {"Futuristic": 7, "Modern": 2},
    "膨胀": {"3D": 7, "Playful": 3},
    "政务": {"Corporate": 8},
}

STYLE_TAGS = {
    "简约": "minimal",
    "时尚": "fashion_forward",
    "实景": "photorealistic",
    "插画": "illustrative",
    "卡通": "cartoon",
    "文艺": "editorial",
    "喜庆": "festive",
    "手绘": "hand_drawn",
    "可爱": "playful",
    "拼贴": "collage",
    "潮酷": "trend_driven",
    "中国风": "traditional_chinese",
    "商务": "corporate",
    "清新": "fresh_palette",
    "扁平": "flat_vector",
    "3D": "three_dimensional",
    "3d": "three_dimensional",
    "复古": "retro",
    "奢华": "luxurious_palette",
    "酸性": "acid_graphic",
    "科技": "technology_aesthetic",
    "膨胀": "inflated_3d",
    "政务": "formal",
}

PURPOSE_DEFAULTS = {
    "营销带货": ("E-commerce Design", "Product Promotion"),
    "交流分享": ("Social Media", "Storytelling"),
    "祝福问候": ("Personal", "Holiday Greeting"),
    "宣传推广": ("Brand Campaign", "Brand Awareness"),
    "通知公告": ("Public Information", "Announcement"),
    "干货科普": ("Education", "Knowledge Summary"),
    "招聘招募": ("Business", "Recruitment"),
    "个人娱乐": ("Personal", "Storytelling"),
    "日月签": ("Personal", "Daily Greeting"),
    "公益宣传": ("Nonprofit Campaign", "Social Awareness"),
    "晒照分享": ("Social Media", "Photo Sharing"),
    "简介介绍": ("Business", "Information Summary"),
    "邀请函": ("Event", "Festival Invitation"),
    "喜报表彰": ("Business", "Achievement Recognition"),
    "直播宣传": ("E-commerce Design", "Live Stream Promotion"),
    "计划总结": ("Business", "Information Summary"),
    "员工关怀": ("Internal Communication", "Employee Care"),
    "社交互动": ("Social Media", "Engagement"),
    "学习素材": ("Education", "Teaching"),
    "价目表": ("E-commerce Design", "Price Promotion"),
    "资讯要闻": ("Editorial", "News Summary"),
    "生日祝福": ("Personal", "Birthday Greeting"),
    "晒单反馈": ("E-commerce Design", "Customer Review"),
}

GENERIC_KEYWORDS = {
    "", "简约", "通用类", "营销带货", "手机全屏海报", "时尚风", "简约风", "蓝色", "实景风",
    "小红书封面", "营销海报", "活动营销", "交流分享", "手机海报", "插画风", "小红书交流分享",
    "优惠营销", "营销", "黄色", "时尚", "优惠活动营销", "绿色", "海报", "红色", "卡通", "电商",
    "可爱", "拼贴风", "文艺", "粉色", "通用", "手绘", "宣传", "带货", "喜庆风", "卡通风",
    "小红书内页", "橙色", "插画", "电商营销", "实景", "全屏手机海报", "潮酷", "喜庆",
    "电商竖版海报", "商务风", "横版海报", "白色", "紫色", "棕色", "文艺风", "小红书",
    "问候", "福利营销", "推广", "3d", "扁平", "灰色", "清新", "商务", "促销", "优惠",
    "手绘风", "活动", "长图海报", "小清新", "易拉宝", "金黄色", "渐变色", "电商素材",
    "方形图", "正方形", "图文", "背景", "背景素材", "横版", "大字风", "大字封面", "大字报",
}

SEMANTIC_CONTENT_TERMS = (
    (("夏至",), "summer_solstice"), (("立夏",), "start_of_summer"),
    (("小满",), "grain_buds"), (("冬至",), "winter_solstice"),
    (("春节", "新春", "过年"), "chinese_new_year"), (("中秋",), "mid_autumn_festival"),
    (("端午",), "dragon_boat_festival"), (("国庆",), "national_day"),
    (("护士节",), "nurses_day"), (("儿童节", "六一"), "childrens_day"),
    (("妇女节", "女神节", "女王节", "三八"), "womens_day"),
    (("母亲节",), "mothers_day"), (("父亲节",), "fathers_day"),
    (("情人节", "七夕", "520"), "valentines_day"), (("圣诞",), "christmas"),
    (("开学", "迎新"), "back_to_school"), (("毕业",), "graduation"),
    (("水逆",), "mercury_retrograde"), (("沟通",), "communication_skills"),
    (("免疫力",), "immune_health"), (("心脏",), "heart_health"),
    (("蛀牙", "牙齿", "口腔"), "dental_health"), (("运动损伤",), "sports_injury_prevention"),
    (("租房", "房源", "房东", "房产中介"), "rental_housing"),
    (("找工作", "求职", "面试"), "job_search"), (("职业方向", "职业规划"), "career_planning"),
    (("专业",), "academic_major"), (("搬家公司", "搬家"), "moving_service"),
    (("人生意义",), "life_purpose"), (("错题集",), "study_review"),
    (("维生素",), "vitamin_supplement"), (("补气血",), "nutrition_and_wellness"),
    (("储存食物", "食物储存"), "food_storage"), (("带娃", "育儿"), "childcare"),
    (("自我认知",), "self_awareness"), (("耳机",), "headphones"),
    (("香氛", "香薰", "蜡烛"), "home_fragrance"), (("连衣裙",), "dress"),
    (("手机壳",), "phone_case"), (("饮品", "奶茶", "茶饮"), "beverage"),
    (("宠物", "萌宠", "猫", "狗"), "pet_care"), (("健身", "运动", "瑜伽"), "fitness"),
    (("招聘", "招募"), "recruitment"), (("公益",), "public_welfare"),
    (("读书",), "reading"), (("旅游", "旅行"), "travel"),
    (("摄影", "晒照", "相册"), "photography"), (("金句", "语录", "摘抄"), "quotation"),
)


def clean_list(value):
    return [item for item in (value or []) if isinstance(item, str) and item.strip()]


def source_fields(entry):
    metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else {}
    keyword_objects = metadata.get("keywords") if isinstance(metadata.get("keywords"), list) else []
    keyword_names = []
    keyword_spells = []
    for item in keyword_objects:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("keyword"), str):
            keyword_names.append(item["keyword"].strip())
        if isinstance(item.get("spell"), str):
            keyword_spells.append((item.get("keyword", "").strip(), item["spell"].strip()))
    title = str(entry.get("title") or "Untitled DesignKit visual").strip()
    purposes = clean_list(metadata.get("purpose_names"))
    industries = clean_list(metadata.get("industry_names"))
    styles = clean_list(metadata.get("style_names"))
    long_tail = str(metadata.get("long_tail_keywords") or "")
    blob = " ".join([title, *keyword_names, *purposes, *industries, *styles])
    return {
        "title": title,
        "metadata": metadata,
        "keyword_names": keyword_names,
        "keyword_spells": keyword_spells,
        "purposes": purposes,
        "industries": industries,
        "styles": styles,
        "blob": blob,
        "long_tail": long_tail,
    }


def classify_type(blob):
    if re.search(r"(?:logo|LOGO|标志设计|店铺头像)", blob):
        return "Logo"
    if re.search(r"(?:视频封面|抖音.*封面|横版视频|竖版视频)", blob):
        return "Video Thumbnail"
    if re.search(r"(?:banner|Banner|BANNER|横幅|易拉宝|展架)", blob):
        return "Banner"
    if re.search(r"(?:简历|证书|菜单|价目表|价格表|个人名片|名片)", blob):
        return "Document"
    if "邀请函" in blob:
        return "Postcard"
    if re.search(r"(?:小红书|公众号首图|公众号次图|朋友圈)", blob):
        return "Social Media Graphic"
    return "Poster"


def classify_context(visual_type, fields):
    blob = fields["blob"]
    title = fields["title"]
    purpose_name = fields["purposes"][0] if fields["purposes"] else ""

    if visual_type == "Logo":
        return "Brand Campaign", "Cover Identity"
    if visual_type == "Video Thumbnail":
        scenario = "Douyin" if "抖音" in blob else "Xiaohongshu" if "小红书" in blob else "Social Media"
        purpose = "Horizontal Video Cover" if re.search(r"横版|横屏", blob) else "Vertical Video Cover"
        return scenario, purpose
    if visual_type == "Social Media Graphic":
        if "小红书" in blob:
            if "内页" in blob or "细节图" in blob:
                return "Social Media", "Xiaohongshu Inner Page"
            if "全屏" in blob and re.search(r"公告|通知", blob):
                return "Social Media", "Xiaohongshu Full-screen Announcement"
            return "Social Media", "Xiaohongshu Cover"
        if "公众号" in blob:
            return "Social Media", "WeChat Post Graphic"
        if "朋友圈" in blob:
            return "Social Media", "WeChat Moments Graphic"
        if re.search(r"晒照|相册|照片", blob):
            return "Social Media", "Photo Sharing"
        return "Social Media", "Storytelling"
    if visual_type == "Banner":
        if re.search(r"跨境|电商|营销带货|优惠|促销", blob):
            purpose = "Cross-border Banner Promotion" if "跨境" in blob else "Coupon Promotion" if "优惠券" in blob else "Product Promotion"
            return "E-commerce Design", purpose
        return "Retail Campaign", "Product Promotion"
    if visual_type == "Postcard":
        return "Event", "Wedding Invitation" if re.search(r"婚礼|结婚|婚庆", blob) else "Festival Invitation"
    if visual_type == "Document":
        if re.search(r"简历|求职", blob):
            return "Personal", "Career Application"
        if re.search(r"菜单|价目表|价格表", blob):
            return "Restaurant" if re.search(r"菜单|餐饮|美食", blob) else "E-commerce Design", "Information Summary" if "菜单" in blob else "Price Promotion"
        if re.search(r"证书|奖状|表彰", blob):
            return "Education", "Achievement Recognition"
        return "Business", "Information Summary"

    if re.search(r"电商主图|主图", title):
        return "E-commerce Design", "E-commerce Main Image"
    if re.search(r"详情页|细节图", title):
        return "E-commerce Design", "Product Feature Introduction"
    if "直播" in title:
        return "E-commerce Design", "Live Stream Promotion"
    if "优惠券" in title:
        return "E-commerce Design", "Coupon Promotion"
    if re.search(r"产品展示|商品展示|卖货|带货|TVC|TikTok|tiktok|淘宝|电商|ozon", title) and not re.search(r"折扣|优惠|促销|满减|嗨购", title):
        return "E-commerce Design", "Product Promotion"
    if re.search(r"生日", title) and re.search(r"祝福|问候|生日", title):
        return "Personal", "Birthday Greeting"
    if re.search(r"节日|节气|春节|新春|中秋|端午|元旦|圣诞|国庆|护士节|儿童节|妇女节|母亲节|父亲节|情人节", title) and re.search(r"祝福|问候|贺", title) and not re.search(r"折扣|优惠|促销|满减|嗨购", title):
        return "Personal", "Holiday Greeting"
    if re.search(r"双11|双十一|双12|双十二|618|年货节", title):
        return "E-commerce Design", "Seasonal Campaign Promotion"
    if re.search(r"折扣|优惠|促销|满减|嗨购", title):
        return "Retail Campaign", "Price Promotion"
    if re.search(r"招聘|招募|求职", blob):
        return "Business", "Recruitment"
    if re.search(r"婚礼|结婚|婚庆", blob) and "邀请" in blob:
        return "Event", "Wedding Invitation"
    if "邀请" in blob:
        return "Event", "Festival Invitation"
    if re.search(r"生日", blob) and re.search(r"祝福|问候|生日", blob):
        return "Personal", "Birthday Greeting"
    if re.search(r"日签|月签|早安", blob):
        return "Personal", "Daily Greeting"
    if re.search(r"节日|节气|春节|新春|中秋|端午|元旦|圣诞|国庆", blob) and re.search(r"祝福|问候|贺", blob):
        return "Personal", "Holiday Greeting"
    if re.search(r"喜报|表彰|获奖|好消息|贺报", blob):
        return "Business", "Achievement Recognition"
    if re.search(r"公益|倡议", blob):
        return "Nonprofit Campaign", "Social Awareness"
    if re.search(r"通知|公告|告示|放假", blob):
        return "Public Information", "Announcement"
    if re.search(r"科普|知识|干货|百科", blob):
        return "Education", "Knowledge Summary"
    if re.search(r"个人介绍|自我介绍|个人简介", blob):
        return "Personal", "Self Introduction"
    if re.search(r"金句|语录|摘抄|诗歌", blob):
        return "Editorial", "Quote Poster"
    if re.search(r"旅游|旅行|景点|出行", blob):
        return "Travel Campaign", "Destination Promotion"
    if re.search(r"楼盘|房产|房地产", blob):
        return "Real Estate Marketing", "Property Listing"
    if not purpose_name and re.search(r"广告|产品|商品|展示|淘宝|电商|套图|促销|TVC|TikTok|tiktok|ozon|外卖", blob):
        return "E-commerce Design", "Product Promotion"
    if not purpose_name and re.search(r"指南|课程表|启蒙|教程|攻略", blob):
        return "Education", "Knowledge Summary"
    if purpose_name in PURPOSE_DEFAULTS:
        return PURPOSE_DEFAULTS[purpose_name]
    return "Social Media", "Storytelling"


def classify_domain(fields, scenario, purpose):
    title = fields["title"]
    for needles, domain in DOMAIN_TERMS:
        if any(needle in title for needle in needles):
            return domain
    keyword_blob = " ".join(fields["keyword_names"])
    for needles, domain in DOMAIN_TERMS:
        if any(needle in keyword_blob for needle in needles):
            return domain
    for industry in fields["industries"]:
        if industry in INDUSTRY_DOMAINS:
            return INDUSTRY_DOMAINS[industry]
    purpose_defaults = {
        "Holiday Greeting": "Holidays & Festivals",
        "Daily Greeting": "Lifestyle",
        "Birthday Greeting": "Birthday",
        "Recruitment": "Recruitment",
        "Career Application": "Career Development",
        "Self Introduction": "Personal Branding",
        "Achievement Recognition": "Achievement Recognition",
        "Photo Sharing": "Photography",
        "Quote Poster": "Literature & Quotes",
        "Social Awareness": "Public Welfare",
        "Announcement": "General Communication",
        "Festival Invitation": "Events & Celebrations",
        "Cover Identity": "Brand Identity",
    }
    if purpose in purpose_defaults:
        return purpose_defaults[purpose]
    if scenario == "Education":
        return "Education"
    if scenario == "Social Media":
        return "Lifestyle"
    return "General"


def detailed_style_tags(fields, metrics):
    tags = []
    for source_style in fields["styles"]:
        for needle, tag in STYLE_TAGS.items():
            if needle in source_style and tag not in tags:
                tags.append(tag)
    blob = fields["blob"]
    for needle, tag in STYLE_TAGS.items():
        if needle in blob and tag not in tags:
            tags.append(tag)
    if metrics["dark_fraction"] >= 0.34:
        tags.append("dark_background")
    elif metrics["light_fraction"] >= 0.42 or metrics["brightness"] >= 0.78:
        tags.append("light_background")
    if metrics["contrast"] >= 0.22:
        tags.append("high_contrast")
    if metrics["saturation"] <= 0.18:
        tags.append("muted_palette")
    if metrics["edge_density"] <= 0.055:
        tags.append("sparse")
    elif metrics["edge_density"] >= 0.15:
        tags.append("dense")
    else:
        tags.append("moderate_density")
    if not tags:
        tags.append("graphic_design")
    return list(dict.fromkeys(tags))


def visual_styles(fields, metrics, visual_type):
    scores = Counter({"Modern": 1})
    source_terms = [fields["title"], *fields["styles"], *fields["keyword_names"]]
    for term in source_terms:
        for needle, additions in STYLE_SCORES.items():
            if needle in term:
                scores.update(additions)
    if visual_type == "Logo":
        scores["Minimal"] += 2
    if metrics["light_fraction"] > 0.62 and metrics["edge_density"] < 0.10:
        scores["Minimal"] += 2
    if metrics["saturation"] > 0.38 and ("卡通" in fields["blob"] or "可爱" in fields["blob"]):
        scores["Playful"] += 2
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    primary, primary_score = ranked[0]
    chosen = [primary]
    for label, score in ranked[1:]:
        if score >= 3 and score >= primary_score * 0.55:
            chosen.append(label)
            break
    return chosen


def ascii_tag(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text or None


def content_keywords(fields, domain, purpose):
    tags = []
    for value in (domain, purpose):
        tag = ascii_tag(value)
        if tag:
            tags.append(tag)
    concept_sets = (
        (("Product", "Price", "Coupon", "E-commerce", "Live Stream"), ("product_hero", "offer_message", "call_to_action")),
        (("Greeting", "Invitation", "Birthday"), ("greeting_text", "decorative_motif", "event_details")),
        (("Recruitment", "Career"), ("job_opening", "role_requirements", "contact_details")),
        (("Knowledge", "Teaching", "Information"), ("information_blocks", "supporting_graphics", "headline_text")),
        (("Announcement", "Awareness"), ("announcement_notice", "headline_text", "supporting_visual")),
        (("Photo", "Storytelling", "Xiaohongshu", "WeChat"), ("photo_collage", "caption_text", "social_post")),
    )
    for needles, values in concept_sets:
        if any(needle in purpose for needle in needles):
            tags.extend(values)
            break
    else:
        tags.extend(("headline_text", "supporting_visual", "information_block"))
    semantic_text = " ".join([str(fields.get("title", "")), *fields.get("keyword_names", [])])
    for needles, tag in SEMANTIC_CONTENT_TERMS:
        if any(needle in semantic_text for needle in needles):
            tags.append(tag)
        if len(dict.fromkeys(tags)) >= 8:
            break
    return list(dict.fromkeys(tags))[:8]


def composition(visual_type, purpose, page_count, width, height):
    if visual_type == "Banner" or width > height * 1.35:
        direction = "left_to_right"
    elif height > width * 1.12:
        direction = "top_to_bottom"
    else:
        direction = "non_directional"
    forms = []
    if page_count > 1:
        forms.extend(("multi_page_sequence", "modular_blocks"))
    elif any(term in purpose for term in ("Product", "Price", "Coupon", "Live Stream")):
        forms.extend(("hero_layout", "stacked_sections"))
    elif any(term in purpose for term in ("Greeting", "Invitation", "Cover Identity")):
        forms.append("centered_composition")
    elif any(term in purpose for term in ("Information", "Knowledge", "Announcement", "Recruitment")):
        forms.extend(("typographic_hierarchy", "modular_blocks"))
    else:
        forms.append("image_panel")
    components = ["headline"]
    if any(term in purpose for term in ("Product", "Price", "Coupon", "Live Stream")):
        components.extend(("hero_image", "offer_copy", "call_to_action"))
    elif "Recruitment" in purpose:
        components.extend(("role_details", "requirements", "contact_information"))
    elif any(term in purpose for term in ("Greeting", "Invitation")):
        components.extend(("message", "decorative_graphics", "event_information"))
    else:
        components.extend(("supporting_visual", "body_copy"))
    return {
        "forms": list(dict.fromkeys(forms)),
        "direction": direction,
        "panels": "multi_page_set" if page_count > 1 else "single_page",
        "components": list(dict.fromkeys(components)),
    }


def subtype_for(visual_type, purpose):
    if visual_type == "Video Thumbnail":
        return "video_cover"
    if visual_type == "Social Media Graphic":
        return "social_media_post"
    if visual_type == "Logo":
        return "brand_logo"
    if visual_type == "Banner":
        return "campaign_banner"
    if visual_type == "Postcard":
        return "invitation_card"
    if visual_type == "Document":
        return "single_page_document"
    if "Product" in purpose or "Price" in purpose:
        return "product_poster"
    return "communication_poster"


def dimensions(fields, images):
    size = fields["metadata"].get("template_size")
    if isinstance(size, dict) and isinstance(size.get("width"), (int, float)) and isinstance(size.get("height"), (int, float)):
        return int(size["width"]), int(size["height"])
    with Image.open(images[0][1]) as image:
        return image.size


def analyze_asset(asset_dir):
    try:
        images = source_images(asset_dir)
        digest = asset_digest(images)
        paths = [path for _, path in images]
        metrics = aggregate_images(paths)
        return images, digest, metrics
    except (Exception, SystemExit) as exc:
        raise RuntimeError(f"{asset_dir}: {exc}") from exc


def safe_analyze(item):
    try:
        return {"result": analyze_asset(item[1])}
    except BaseException as exc:
        return {"error": str(exc)}


def build_record(entry, images, metrics):
    fields = source_fields(entry)
    visual_type = classify_type(fields["blob"])
    scenario, purpose = classify_context(visual_type, fields)
    domain = classify_domain(fields, scenario, purpose)
    width, height = dimensions(fields, images)
    detailed_styles = detailed_style_tags(fields, metrics)
    palettes = choose_palettes(metrics, {"style": detailed_styles})
    styles = visual_styles(fields, metrics, visual_type)
    keywords = content_keywords(fields, domain, purpose)
    visible_keywords = [value for value in fields["keyword_names"] if value][:12]
    keyword_note = f" Source keywords: {', '.join(visible_keywords)}." if visible_keywords else ""
    content = (
        f"A {visual_type.lower()} for {purpose.lower()} about {domain}. "
        f"The source title is “{fields['title']}”.{keyword_note}"
    )
    record = {
        "type": visual_type,
        "scenario": scenario,
        "purpose": purpose,
        "domain": domain,
        "visual_styles": styles,
        "color_palettes": palettes,
        "subtype": subtype_for(visual_type, purpose),
        "secondary_purposes": [],
        "content_keywords": keywords,
        "content": content,
        "structure": composition(visual_type, purpose, len(images), width, height),
        "style": detailed_styles,
        "vocabulary_decisions": [],
    }
    record = retag_metadata(record)
    return record, fields, {"width": width, "height": height}


class VocabularyManager:
    def __init__(self, meta):
        self.meta = meta
        self.indexes = {}
        vocabulary = meta.setdefault("vocabulary", {})
        aliases = meta.setdefault("aliases", {})
        for facet in ("type", "scenario", "purpose", "domain", "subject", "visual_style", "color_palette", "content_keywords", "structure", "style"):
            values = vocabulary.setdefault(facet, [])
            index = {norm(value): value for value in values}
            for alias, canonical in aliases.setdefault(facet, {}).items():
                if norm(canonical) in index:
                    index[norm(alias)] = index[norm(canonical)]
            self.indexes[facet] = index

    def canonicalize(self, record):
        decisions = []
        resolved = {}
        for facet, values in facet_values(record).items():
            output = []
            seen = set()
            for value in values:
                key = norm(value)
                if key in seen:
                    continue
                seen.add(key)
                canonical = self.indexes[facet].get(key)
                if canonical:
                    output.append(canonical)
                    decisions.append({"facet": facet, "term": value, "action": "reuse", "canonical": canonical})
                else:
                    canonical = value.strip()
                    output.append(canonical)
                    self.meta["vocabulary"][facet].append(canonical)
                    self.indexes[facet][key] = canonical
                    decisions.append({
                        "facet": facet,
                        "term": canonical,
                        "action": "create",
                        "reason": "Source metadata and inspected image evidence require this reusable search label.",
                    })
            resolved[facet] = output
        record["type"] = resolved["type"][0]
        record["scenario"] = resolved["scenario"][0]
        record["purpose"] = resolved["purpose"][0]
        record["secondary_purposes"] = resolved["purpose"][1:]
        record["domain"] = resolved["domain"][0]
        record["subject"] = resolved["subject"][0]
        record["visual_styles"] = resolved["visual_style"]
        record["color_palettes"] = resolved["color_palette"]
        record["content_keywords"] = resolved["content_keywords"]
        record["structure"]["forms"] = resolved["structure"]
        record["style"] = resolved["style"]
        record["vocabulary_decisions"] = decisions
        validate_record(record)
        return record

    def sort(self):
        for values in self.meta["vocabulary"].values():
            if isinstance(values, list):
                values.sort(key=norm)


def ensure_catalog_path(catalog, metadata, skill_path):
    type_array = catalog.setdefault(metadata["type"], [])
    scenario_array = find_or_add(type_array, metadata["scenario"])
    purpose_array = find_or_add(scenario_array, metadata["purpose"])
    domain_array = find_or_add(purpose_array, metadata["domain"])
    subject_array = find_or_add(domain_array, metadata["subject"])
    visual_style_array = find_or_add(subject_array, metadata["visual_styles"][0])
    template_paths = find_or_add(visual_style_array, metadata["color_palettes"][0])
    if skill_path not in template_paths:
        if len(template_paths) >= 10:
            raise RuntimeError("target leaf already contains 10 templates; refine Subject before archiving")
        template_paths.append(skill_path)


def sort_catalog_tree(value):
    if not isinstance(value, list):
        return
    if all(isinstance(item, str) for item in value):
        value.sort()
        return
    for item in value:
        if isinstance(item, dict):
            for child in item.values():
                sort_catalog_tree(child)
    value.sort(key=lambda item: norm(next(iter(item))) if isinstance(item, dict) and item else "")


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.aixio-bulk.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def append_jsonl(handle, payload):
    handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    handle.flush()


def load_report(path):
    results = {}
    if not path.is_file():
        return results
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            source_key = item.get("source_key")
            if source_key:
                results[source_key] = item
    return results


def load_entries(source_root, normal_manifest, extra_manifest):
    entries = {}
    for entry in load_json(normal_manifest):
        files = entry.get("files") or []
        root_name = str(files[0]).split("/", 1)[0] if files else f"template-{entry.get('template_id')}"
        entries[root_name] = entry
    for entry in load_json(extra_manifest):
        files = entry.get("files") or []
        root_name = str(files[0]).split("/", 1)[0] if files else str(entry.get("key", "")).replace("ai-", "ai-template-").replace("agent-", "agent-template-")
        entries[root_name] = entry
    actual = []
    for child in source_root.iterdir():
        asset_dir = child / "aixio"
        if child.is_dir() and asset_dir.is_dir():
            entry = entries.get(child.name, {"template_id": child.name, "title": child.name, "files": []})
            actual.append((child.name, asset_dir, entry))
    actual.sort(key=lambda item: item[0])
    missing = sorted(set(entries) - {item[0] for item in actual})
    return actual, missing


def create_item(library, record, images, digest):
    template_id = f"tpl-{digest[:20]}"
    skill_path = f"items/{slug(record['type'])}/{template_id}"
    item_dir = template_directory(library, skill_path)
    if item_dir.exists():
        metadata_path = checked_child(item_dir, "metadata.json")
        if metadata_path.is_file():
            metadata = load_json(metadata_path)
            if existing_hash(library, skill_path, metadata) == digest:
                return skill_path, metadata, False
        raise RuntimeError(f"target collision: {item_dir}")
    item_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{template_id}.", dir=item_dir.parent))
    try:
        references = asset_names(images)
        (staging / "assets").mkdir()
        staged_images = []
        for (_, image), name in zip(images, references):
            destination = staging / "assets" / name
            preserve_asset(image, destination)
            staged_images.append((name, destination))
        if asset_digest(staged_images) != digest:
            raise RuntimeError("reference assets changed during archive")
        metadata = {
            "schema_version": "1.2",
            "id": template_id,
            "sha256": digest,
            "sha256_schema": ASSET_DIGEST_SCHEMA,
            "generation_ready": False,
            "reference_assets": references,
            "type": record["type"],
            "scenario": record["scenario"],
            "purpose": record["purpose"],
            "domain": record["domain"],
            "subject": record["subject"],
            "visual_styles": record["visual_styles"],
            "color_palettes": record["color_palettes"],
            "subtype": record.get("subtype"),
            "domain_path": record.get("domain_path", []),
            "subject_path": record.get("subject_path", []),
            "secondary_purposes": record.get("secondary_purposes", []),
            "content_keywords": record["content_keywords"],
            "content": record["content"].strip(),
            "structure": record["structure"],
            "style": record["style"],
        }
        (staging / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (staging / TEMPLATE_SKILL_FILENAME).write_text(make_skill(metadata, references), encoding="utf-8")
        staging.rename(item_dir)
        return skill_path, metadata, True
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging)
        raise


def checkpoint(catalog_path, state_path, catalog, vocab, summary, final=False):
    vocab.sort()
    if final:
        for key, value in catalog.items():
            if key != "_meta":
                sort_catalog_tree(value)
    write_json_atomic(catalog_path, catalog)
    state = {**summary, "updated_at": datetime.now().isoformat(timespec="seconds"), "complete": final}
    write_json_atomic(state_path, state)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--extra-manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--workers", type=int, default=min(6, max(os.cpu_count() or 2, 2)))
    parser.add_argument("--checkpoint-every", type=int, default=1000)
    args = parser.parse_args()

    library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args, library)
    with archive_lock(library):
        return run(args, library)


def run(args, library):
    source_root = args.source.expanduser().resolve()
    normal_manifest = (args.manifest or source_root / "manifest.json").resolve()
    extra_manifest = (args.extra_manifest or source_root / "extra_manifest.json").resolve()
    catalog_path = checked_child(library, "catalog.json")
    catalog = load_json(catalog_path)
    if catalog.get("_meta", {}).get("schema_version") != "5.0":
        raise SystemExit("ERROR: target catalog must use schema 5.0")

    entries, missing_sources = load_entries(source_root, normal_manifest, extra_manifest)
    empty_sources = []
    eligible = []
    for source_key, asset_dir, entry in entries:
        if any(path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES for path in asset_dir.rglob("*")):
            eligible.append((source_key, asset_dir, entry))
        else:
            empty_sources.append(source_key)
    eligible = eligible[max(args.start_index, 0):]
    if args.limit is not None:
        eligible = eligible[:max(args.limit, 0)]

    if not args.apply:
        sample_results = []
        style_counts = Counter()
        palette_counts = Counter()
        type_counts = Counter()
        scenario_counts = Counter()
        purpose_counts = Counter()
        domain_counts = Counter()
        failures = []
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            analyzed = executor.map(safe_analyze, eligible)
            for (source_key, asset_dir, entry), analysis in zip(eligible, analyzed):
                if "error" in analysis:
                    failures.append({"source_key": source_key, "error": analysis["error"]})
                    continue
                images, digest, metrics = analysis["result"]
                record, fields, size = build_record(entry, images, metrics)
                type_counts[record["type"]] += 1
                scenario_counts[record["scenario"]] += 1
                purpose_counts[record["purpose"]] += 1
                domain_counts[record["domain"]] += 1
                style_counts.update(record["visual_styles"])
                palette_counts.update(record["color_palettes"])
                if len(sample_results) < 30:
                    sample_results.append({
                        "source_key": source_key,
                        "asset": asset_dir.relative_to(source_root).as_posix(),
                        "title": fields["title"],
                        "digest": digest,
                        "size": size,
                        "assets": len(images),
                        "record": record,
                        "pixel_metrics": metrics,
                    })
        print(json.dumps({
            "mode": "dry-run",
            "templates_discovered": len(entries),
            "templates_selected": len(eligible),
            "missing_manifest_sources": missing_sources,
            "empty_aixio_sources": empty_sources,
            "failures": failures,
            "counts": {
                "type": type_counts,
                "scenario": scenario_counts,
                "purpose": purpose_counts,
                "domain": domain_counts,
                "visual_style": style_counts,
                "color_palette": palette_counts,
            },
            "samples": sample_results,
        }, ensure_ascii=False, indent=2))
        return

    state_dir = library / ".bulk-archive" / "designkit-aixio"
    state_dir.mkdir(parents=True, exist_ok=True)
    report_path = state_dir / "report.jsonl"
    candidates_path = state_dir / "candidate-records.jsonl"
    state_path = state_dir / "state.json"
    previous = load_report(report_path)
    catalog_paths = catalog_templates(catalog)

    digest_to_path = {}
    metadata_by_path = {}
    repaired_at_start = 0
    for metadata_path in sorted(metadata_files(library)):
        metadata = load_json(metadata_path)
        skill_path = metadata_path.parent.relative_to(library).as_posix()
        metadata_by_path[skill_path] = metadata
        digest = existing_hash(library, skill_path, metadata)
        if digest:
            digest_to_path.setdefault(digest, skill_path)
        if template_key(skill_path) not in catalog_paths:
            ensure_catalog_path(catalog, metadata, skill_path)
            catalog_paths[template_key(skill_path)] = skill_path
            repaired_at_start += 1

    backup_path = None
    if not report_path.exists():
        backup_dir = library / ".taxonomy-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = backup_dir / f"aixio-bulk-{stamp}-catalog.json"
        shutil.copy2(catalog_path, backup_path)

    vocab = VocabularyManager(catalog["_meta"])
    summary = {
        "mode": "apply",
        "templates_discovered": len(entries),
        "templates_eligible": len(eligible),
        "missing_manifest_source_count": len(missing_sources),
        "empty_aixio_source_count": len(empty_sources),
        "processed_this_run": 0,
        "created": 0,
        "duplicates": 0,
        "resumed_skips": 0,
        "catalog_repairs": repaired_at_start,
        "failures": 0,
        "reference_assets_inspected": 0,
        "backup": str(backup_path) if backup_path else None,
    }

    pending = []
    for item in eligible:
        source_key = item[0]
        prior = previous.get(source_key)
        prior_path = prior.get("skill_path") if prior else None
        if prior and prior.get("status") in {"created", "duplicate", "repaired"} and isinstance(prior_path, str):
            metadata = metadata_by_path.get(prior_path)
            if metadata and (library / prior_path).is_dir():
                if template_key(prior_path) not in catalog_paths:
                    ensure_catalog_path(catalog, metadata, prior_path)
                    catalog_paths[template_key(prior_path)] = prior_path
                    summary["catalog_repairs"] += 1
                summary["resumed_skips"] += 1
                continue
        pending.append(item)

    with report_path.open("a", encoding="utf-8") as report_handle, candidates_path.open("a", encoding="utf-8") as candidate_handle:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            analyzed = executor.map(safe_analyze, pending)
            for index, ((source_key, asset_dir, entry), analysis) in enumerate(zip(pending, analyzed), 1):
                try:
                    if "error" in analysis:
                        raise RuntimeError(analysis["error"])
                    images, digest, metrics = analysis["result"]
                    summary["reference_assets_inspected"] += len(images)
                    duplicate_path = digest_to_path.get(digest)
                    if duplicate_path:
                        status = "duplicate"
                        skill_path = duplicate_path
                        summary["duplicates"] += 1
                    else:
                        item = f"tpl-{digest[:20]}"
                        if item in catalog_paths:
                            raise ValueError(f"Verify the existing template ID {item} at {catalog_paths[item]}.")
                        record, fields, size = build_record(entry, images, metrics)
                        record = vocab.canonicalize(record)
                        append_jsonl(candidate_handle, {
                            "source_key": source_key,
                            "asset": asset_dir.relative_to(source_root).as_posix(),
                            "title": fields["title"],
                            "size": size,
                            "reference_asset_count": len(images),
                            "pixel_metrics": metrics,
                            "record": record,
                        })
                        skill_path, metadata, created = create_item(library, record, images, digest)
                        ensure_catalog_path(catalog, metadata, skill_path)
                        catalog_paths[item] = skill_path
                        digest_to_path[digest] = skill_path
                        metadata_by_path[skill_path] = metadata
                        status = "created" if created else "repaired"
                        summary["created" if created else "catalog_repairs"] += 1
                    append_jsonl(report_handle, {
                        "source_key": source_key,
                        "status": status,
                        "skill_path": skill_path,
                        "digest": digest,
                        "reference_asset_count": len(images),
                    })
                except BaseException as exc:
                    summary["failures"] += 1
                    append_jsonl(report_handle, {"source_key": source_key, "status": "failure", "error": str(exc)})
                summary["processed_this_run"] += 1
                if index % 100 == 0:
                    print(json.dumps({
                        "progress": index,
                        "pending": len(pending),
                        "created": summary["created"],
                        "duplicates": summary["duplicates"],
                        "failures": summary["failures"],
                        "reference_assets_inspected": summary["reference_assets_inspected"],
                    }, ensure_ascii=False), flush=True)
                if index % max(args.checkpoint_every, 1) == 0:
                    checkpoint(catalog_path, state_path, catalog, vocab, summary)

    checkpoint(catalog_path, state_path, catalog, vocab, summary, final=summary["failures"] == 0)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["failures"]:
        raise SystemExit("ERROR: some assets failed; rerun after reviewing report.jsonl")


if __name__ == "__main__":
    configure_utf8()
    main()
