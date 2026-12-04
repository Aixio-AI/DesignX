#!/usr/bin/env python3
"""Deterministic seven-facet taxonomy rules shared by archive and migration tools."""

from __future__ import annotations

import json
import re
import unicodedata


SOLAR_TERMS = (
    ("立春", "Start of Spring"), ("雨水", "Rain Water"), ("惊蛰", "Awakening of Insects"),
    ("春分", "Spring Equinox"), ("清明", "Qingming"), ("谷雨", "Grain Rain"),
    ("立夏", "Start of Summer"), ("小满", "Grain Buds"), ("芒种", "Grain in Ear"),
    ("夏至", "Summer Solstice"), ("小暑", "Minor Heat"), ("大暑", "Major Heat"),
    ("立秋", "Start of Autumn"), ("处暑", "End of Heat"), ("白露", "White Dew"),
    ("秋分", "Autumn Equinox"), ("寒露", "Cold Dew"), ("霜降", "Frost's Descent"),
    ("立冬", "Start of Winter"), ("小雪", "Minor Snow"), ("大雪", "Major Snow"),
    ("冬至", "Winter Solstice"), ("小寒", "Minor Cold"), ("大寒", "Major Cold"),
)


TOPIC_RULES = (
    # Education and calendar topics must run before retail/product fallbacks.
    (r"开学|新学期|返校|校园迎新|新生迎新|back[ -]?to[ -]?school", "Education & Campus", "Back-to-School Season"),
    (r"毕业|graduation", "Education & Campus", "Graduation Season"),
    (r"高考|college entrance", "Education & Campus", "College Entrance Examination"),
    (r"考研|研究生考试|postgraduate exam", "Education & Campus", "Postgraduate Entrance Examination"),
    (r"中考|期末考试|考试冲刺|备考|exam preparation", "Education & Campus", "Exam Preparation"),
    (r"幼儿园|早教|启蒙|early childhood", "Education & Campus", "Early Childhood Education"),
    (r"招生|课程报名|培训班", "Education & Campus", "Course Enrollment"),
    (r"教师节|teachers?' day", "Holidays & Celebrations", "Teachers' Day"),
    (r"春节|新春|过年|年货节|chinese new year", "Holidays & Celebrations", "Chinese New Year"),
    (r"元旦|new year'?s day", "Holidays & Celebrations", "New Year's Day"),
    (r"中秋|mid[- ]autumn", "Holidays & Celebrations", "Mid-Autumn Festival"),
    (r"端午|dragon boat", "Holidays & Celebrations", "Dragon Boat Festival"),
    (r"元宵|lantern festival", "Holidays & Celebrations", "Lantern Festival"),
    (r"国庆|national day", "Holidays & Celebrations", "National Day"),
    (r"劳动节|五一|labou?r day", "Holidays & Celebrations", "Labour Day"),
    (r"妇女节|女神节|女王节|三八|women'?s day", "Holidays & Celebrations", "Women's Day"),
    (r"母亲节|mother'?s day", "Holidays & Celebrations", "Mother's Day"),
    (r"父亲节|father'?s day", "Holidays & Celebrations", "Father's Day"),
    (r"情人节|七夕|valentine", "Holidays & Celebrations", "Valentine's Day"),
    (r"圣诞|christmas", "Holidays & Celebrations", "Christmas"),
    (r"儿童节|六一|children'?s day", "Holidays & Celebrations", "Children's Day"),
    (r"护士节|nurses?' day", "Holidays & Celebrations", "Nurses' Day"),
    (r"五四青年节|青年节|youth day", "Holidays & Celebrations", "Youth Day"),
    (r"建党节|七一建党|cpc founding day", "Holidays & Celebrations", "CPC Founding Day"),
    (r"建军节|八一建军|army day", "Holidays & Celebrations", "Army Day"),
    (r"烈士纪念日|martyrs?' day", "Holidays & Celebrations", "Martyrs' Day"),
    (r"抗战胜利|胜利纪念日|victory day", "Holidays & Celebrations", "Victory Day"),
    (r"国家宪法日|constitution day", "Public Affairs & Community", "Constitution Day"),
    (r"国家安全教育日|national security education day", "Public Affairs & Community", "National Security Education Day"),
    (r"学雷锋|learn from lei feng", "Public Affairs & Community", "Learn from Lei Feng Campaign"),
    (r"感恩节|thanksgiving", "Holidays & Celebrations", "Thanksgiving"),
    (r"复活节|easter", "Holidays & Celebrations", "Easter"),
    (r"国际接吻日|kissing day", "Holidays & Celebrations", "International Kissing Day"),
    (r"双十一|双11|double 11", "Retail Calendar & Shopping Events", "Double 11 Shopping Festival"),
    (r"双十二|双12|double 12", "Retail Calendar & Shopping Events", "Double 12 Shopping Festival"),
    (r"618", "Retail Calendar & Shopping Events", "618 Shopping Festival"),
    (r"黑色星期五|black friday", "Retail Calendar & Shopping Events", "Black Friday"),
    (r"生日|birthday", "Events & Celebrations", "Birthday Celebration"),
    (r"婚礼|婚庆|结婚|wedding", "Events & Celebrations", "Wedding Celebration"),

    # Careers and business.
    (r"校园招聘|校招|秋招|春招|campus recruitment", "Careers & Employment", "Campus Recruitment"),
    (r"招聘|招募|岗位招聘|job recruitment", "Careers & Employment", "Job Recruitment"),
    (r"求职|找工作|面试|简历|job search", "Careers & Employment", "Job Search"),
    (r"职业规划|职业方向|career planning", "Careers & Employment", "Career Planning"),
    (r"升学规划|选专业|专业选择", "Education & Campus", "Academic Pathway Planning"),
    (r"excel|办公软件|软件技能", "Education & Digital Skills", "Office Software Skills"),
    (r"述职|工作总结|年终总结|annual report", "Business & Professional Services", "Work Summary & Performance Review"),
    (r"喜报|表彰|获奖|荣誉榜|achievement recognition", "Business & Professional Services", "Achievement Recognition"),
    (r"新人介绍|欢迎新员工|新员工|新人入职|新人墙|employee onboarding", "Business & Professional Services", "Employee Onboarding"),

    # Electronics and appliances. Generic “手机海报/电脑界面” phrases are removed first.
    (r"手机壳|phone case", "Consumer Electronics", "Smartphone Case"),
    (r"airpods", "Consumer Electronics", "Apple AirPods"),
    (r"iphone|苹果手机", "Consumer Electronics", "Apple iPhone"),
    (r"ipad", "Consumer Electronics", "Apple iPad"),
    (r"macbook", "Consumer Electronics", "Apple MacBook"),
    (r"笔记本电脑|laptop", "Consumer Electronics", "Laptop Computer"),
    (r"台式电脑|一体机|desktop computer", "Consumer Electronics", "Desktop Computer"),
    (r"电脑摄像头|网络摄像头|webcam", "Consumer Electronics", "Webcam"),
    (r"数码相机|微单|单反|照相机|digital camera", "Consumer Electronics", "Digital Camera"),
    (r"耳机|headphones?|earbuds?", "Consumer Electronics", "Headphones"),
    (r"智能手表|apple watch|smartwatch", "Consumer Electronics", "Smartwatch"),
    (r"投影仪|projector", "Consumer Electronics", "Projector"),
    (r"音响|音箱|speaker", "Consumer Electronics", "Speaker & Audio Device"),
    (r"鼠标|computer mouse", "Consumer Electronics", "Computer Mouse"),
    (r"机械键盘|电脑键盘|keyboard", "Consumer Electronics", "Computer Keyboard"),
    (r"充电宝|移动电源|power bank", "Consumer Electronics", "Power Bank"),
    (r"充电器|数据线|charger|charging cable", "Consumer Electronics", "Charger & Cable"),
    (r"手机软件|手机app|移动应用|mobile apps?", "Technology & Digital Services", "Mobile Applications"),
    (r"电脑挑选|电脑选购|电脑产品", "Consumer Electronics", "Computer"),
    (r"智能手机|手机性能|手机新品|手机产品|手机测评|smartphone", "Consumer Electronics", "Smartphone"),
    (r"智能家居|smart home", "Consumer Electronics", "Smart Home Technology"),
    (r"数码家电|数码产品|consumer electronics", "Consumer Electronics", "Consumer Electronics Collection"),
    (r"电视机|电视\b|television", "Home Appliances", "Television"),
    (r"冰箱|refrigerator", "Home Appliances", "Refrigerator"),
    (r"洗衣机|washing machine", "Home Appliances", "Washing Machine"),
    (r"空调|air conditioner", "Home Appliances", "Air Conditioner"),
    (r"电饭煲|电饭锅|electric cooker", "Home Appliances", "Electric Rice Cooker"),
    (r"吸尘器|扫地机器人|vacuum", "Home Appliances", "Vacuum Cleaner"),
    (r"咖啡机|coffee machine", "Home Appliances", "Coffee Machine"),
    (r"厨房家电|小家电|家电选购|home appliance", "Home Appliances", "Home Appliance Collection"),
    (r"智能家电|家电", "Home Appliances", "Home Appliance Collection"),

    # Beauty and fashion.
    (r"口红|唇膏|lipstick", "Beauty & Personal Care", "Lipstick"),
    (r"香水|perfume", "Beauty & Personal Care", "Perfume"),
    (r"面膜|facial mask", "Beauty & Personal Care", "Facial Mask"),
    (r"防晒|sunscreen", "Beauty & Personal Care", "Sunscreen"),
    (r"洁面|洗面奶|facial cleanser", "Beauty & Personal Care", "Facial Cleanser"),
    (r"面霜|face cream", "Beauty & Personal Care", "Face Cream"),
    (r"眼影|eye shadow|眼妆", "Beauty & Personal Care", "Eye Makeup"),
    (r"护肤|美妆|化妆品|skincare|makeup", "Beauty & Personal Care", "Beauty & Skincare"),
    (r"美发|理发|烫染|脱毛|医美|植发|纹眉", "Beauty & Personal Care", "Beauty Service Pricing & Promotion"),
    (r"美容院|美甲|美睫|beauty service", "Beauty & Personal Care", "Beauty Services"),
    (r"连衣裙|dress", "Fashion & Accessories", "Dress"),
    (r"汉服|traditional dress", "Fashion & Accessories", "Traditional Dress"),
    (r"女装|women'?s fashion", "Fashion & Accessories", "Women's Fashion"),
    (r"男装|men'?s fashion", "Fashion & Accessories", "Men's Fashion"),
    (r"童装|children'?s clothing", "Fashion & Accessories", "Children's Clothing"),
    (r"校服|school uniform", "Fashion & Accessories", "School Uniform"),
    (r"跑鞋|运动鞋|running shoes", "Fashion & Accessories", "Athletic Shoes"),
    (r"鞋|shoes?", "Fashion & Accessories", "Footwear"),
    (r"帆布包|托特包|tote", "Fashion & Accessories", "Tote Bag"),
    (r"旅行包|行李包|duffel", "Fashion & Accessories", "Travel Bag"),
    (r"箱包|包包|handbag|bags?", "Fashion & Accessories", "Bags & Luggage"),
    (r"戒指|项链|珠宝|首饰|jewel", "Fashion & Accessories", "Jewelry"),
    (r"墨镜|眼镜|eyewear", "Fashion & Accessories", "Eyewear"),
    (r"穿搭|服装|衣服|fashion", "Fashion & Accessories", "Fashion Styling"),

    # Food and drink.
    (r"月饼|mooncake", "Food & Beverage", "Mooncake"),
    (r"咖啡|coffee", "Food & Beverage", "Coffee"),
    (r"奶茶|茶饮|milk tea", "Food & Beverage", "Tea Beverage"),
    (r"果汁|juice", "Food & Beverage", "Fruit Juice"),
    (r"火锅|hot pot", "Food & Beverage", "Hot Pot"),
    (r"蛋糕|cupcake|cake", "Food & Beverage", "Cake & Dessert"),
    (r"面包|贝果|bread|bagel", "Food & Beverage", "Bread & Bakery"),
    (r"巧克力|chocolate", "Food & Beverage", "Chocolate & Confectionery"),
    (r"零食|snack", "Food & Beverage", "Snack Foods"),
    (r"水果|生鲜|fresh produce", "Food & Grocery", "Fresh Produce"),
    (r"菜单|酒单|menu", "Food & Beverage", "Menu & Price List"),
    (r"餐饮|美食|restaurant|food", "Food & Beverage", "Food & Dining"),

    # Home, health, family, sports, pets, travel and services.
    (r"香薰|香氛|蜡烛|home fragrance", "Home & Living", "Home Fragrance"),
    (r"水杯|杯子|drinkware", "Home & Living", "Drinkware"),
    (r"锅具|不粘锅|cookware", "Home & Living", "Cookware"),
    (r"洗护产品|洗衣液|清洁用品", "Home & Living", "Household Cleaning Products"),
    (r"日用品|生活百货", "Home & Living", "Household Goods"),
    (r"家具|家居|家装|home decor|furniture", "Home & Living", "Home Interior & Furniture"),
    (r"文具|活页本|stationery", "Education & Office Supplies", "Stationery"),
    (r"书包|school backpack", "Education & Office Supplies", "School Backpack"),
    (r"母婴|婴儿|宝宝|育儿|childcare", "Parenting & Family", "Parenting & Childcare"),
    (r"宠物用品|pet supplies", "Pets & Animal Care", "Pet Supplies"),
    (r"猫咪|养猫|cat care|\bcats?\b", "Pets & Animal Care", "Cats"),
    (r"狗狗|养狗|\bdogs?\b", "Pets & Animal Care", "Dogs"),
    (r"宠物|萌宠|\bpet\b", "Pets & Animal Care", "Pet Care"),
    (r"瑜伽|yoga", "Sports & Fitness", "Yoga"),
    (r"健身|fitness", "Sports & Fitness", "Fitness Training"),
    (r"足球|football", "Sports & Fitness", "Football"),
    (r"羽毛球|badminton", "Sports & Fitness", "Badminton"),
    (r"骑行|自行车|bicycle", "Sports & Fitness", "Cycling"),
    (r"运动损伤|sports injury", "Medicine & Healthcare", "Sports Injury Prevention"),
    (r"牙齿|口腔|蛀牙|dental", "Medicine & Healthcare", "Dental Health"),
    (r"心脏|heart health", "Medicine & Healthcare", "Heart Health"),
    (r"免疫力|immune", "Medicine & Healthcare", "Immune Health"),
    (r"维生素|营养|nutrition", "Medicine & Healthcare", "Nutrition & Wellness"),
    (r"中医|traditional chinese medicine", "Medicine & Healthcare", "Traditional Chinese Medicine"),
    (r"养生|抗衰|寒性食物|wellness", "Medicine & Healthcare", "Everyday Wellness"),
    (r"医疗|健康|保健|医院|healthcare", "Medicine & Healthcare", "General Health & Wellness"),
    (r"租房|房源|房东|rental", "Housing & Real Estate", "Rental Housing"),
    (r"楼盘|住宅|property listing|real estate", "Housing & Real Estate", "Residential Property"),
    (r"保险|insurance", "Finance & Insurance", "Insurance"),
    (r"股票|证券|stock market", "Finance & Insurance", "Stock Market Investing"),
    (r"理财|投资|personal finance|investing", "Finance & Insurance", "Personal Finance"),
    (r"金融|finance", "Finance & Insurance", "Financial Services"),
    (r"财经知识|金融知识", "Finance & Insurance", "Financial Literacy"),
    (r"旅游|旅行|景点|出行|tourism|travel", "Travel & Tourism", "Travel & Destination"),
    (r"花店|鲜花|花艺|florist", "Flowers & Floristry", "Flower Shop Products & Services"),
    (r"摄影|拍照|相册|photography", "Arts, Media & Culture", "Photography"),
    (r"金句|语录|摘抄|诗歌|quotation", "Arts, Media & Culture", "Literature & Quotations"),
    (r"好物推荐|商品配图|产品推荐", "Retail & Consumer Goods", "General Merchandise Recommendations"),
    (r"公益|public welfare", "Public Affairs & Community", "Public Welfare"),
    (r"政务|政府宣传", "Public Affairs & Community", "Government Communication"),
    (r"团建|员工活动|team building", "Business & Professional Services", "Team Building"),
    (r"试营业|今日营业|营业啦|开业", "Business & Professional Services", "Store Opening & Business Hours"),
    (r"朋友圈集赞|社群福利|宣传引流|活动引流", "Advertising, Branding & Media", "Social Media Audience Engagement"),
    (r"日签|月签|早安|晚安|周末愉快|月你好|每日一签", "Lifestyle & Culture", "Daily & Monthly Inspiration"),
    (r"朋友圈美学|社交生活|生活感悟", "Lifestyle & Culture", "Social Media Lifestyle Content"),
    (r"个人艺术展|艺术展|art exhibition", "Arts, Media & Culture", "Art Exhibition"),
    (r"个人名片|商务名片|电子名片|business card", "Advertising, Branding & Media", "Personal & Business Card"),
    (r"朋友圈背景|社交背景|背景图", "Lifestyle & Culture", "Social Profile Background"),
    (r"企业宣传|公司简介|企业简介|corporate profile", "Business & Professional Services", "Corporate Profile"),
    (r"课程|兴趣班|培训", "Education & Campus", "Course & Training Program"),
    (r"价目表|价格表|报价", "Business & Professional Services", "Service Price List"),
    (r"人工智能|生成式ai|generative ai|ai agents?", "Technology & Digital Services", "Artificial Intelligence"),
    (r"互联网|网络科技|internet", "Technology & Digital Services", "Internet Technology"),
)


GENERIC_OLD_DOMAINS = {
    "Consumer Electronics", "Lifestyle", "General", "Back to School", "Beauty & Skincare", "Fashion & Accessories",
    "Food & Beverage", "Education", "Food & Grocery", "Travel & Tourism", "Parenting & Childcare",
    "Household Goods", "Home & Interior", "Entertainment", "Sports & Fitness", "Healthcare", "Pets",
    "Internet & Technology", "Finance & Insurance", "Industrial Equipment", "Local Services",
    "Government & Public Affairs", "Advertising & Media", "Flowers & Pets", "Beauty Services",
}


EXACT_DOMAIN_MAP = {
    "Solar Terms": ("Traditional Culture & Seasonal Events", "Twenty-four Solar Terms"),
    "Chinese New Year": ("Holidays & Celebrations", "Chinese New Year"),
    "New Year's Day": ("Holidays & Celebrations", "New Year's Day"),
    "Mid-Autumn Festival": ("Holidays & Celebrations", "Mid-Autumn Festival"),
    "Dragon Boat Festival": ("Holidays & Celebrations", "Dragon Boat Festival"),
    "Qingming Festival": ("Holidays & Celebrations", "Qingming Festival"),
    "National Day": ("Holidays & Celebrations", "National Day"),
    "Labour Day": ("Holidays & Celebrations", "Labour Day"),
    "Labor Day": ("Holidays & Celebrations", "Labour Day"),
    "Women's Day": ("Holidays & Celebrations", "Women's Day"),
    "Mother's Day": ("Holidays & Celebrations", "Mother's Day"),
    "Father's Day": ("Holidays & Celebrations", "Father's Day"),
    "Valentine's Day": ("Holidays & Celebrations", "Valentine's Day"),
    "Christmas": ("Holidays & Celebrations", "Christmas"),
    "Children's Day": ("Holidays & Celebrations", "Children's Day"),
    "Teachers' Day": ("Holidays & Celebrations", "Teachers' Day"),
    "Birthday": ("Events & Celebrations", "Birthday Celebration"),
    "Wedding": ("Events & Celebrations", "Wedding Celebration"),
    "Graduation": ("Education & Campus", "Graduation Season"),
    "College Entrance Examination": ("Education & Campus", "College Entrance Examination"),
    "Recruitment": ("Careers & Employment", "Job Recruitment"),
    "Campus Recruitment": ("Careers & Employment", "Campus Recruitment"),
    "Career Development": ("Careers & Employment", "Career Development"),
    "Job Search": ("Careers & Employment", "Job Search"),
    "Headphones": ("Consumer Electronics", "Headphones"),
    "Camera": ("Consumer Electronics", "Digital Camera"),
    "Digital Camera": ("Consumer Electronics", "Digital Camera"),
    "Smartphone": ("Consumer Electronics", "Smartphone"),
    "Laptop": ("Consumer Electronics", "Laptop Computer"),
    "Television": ("Home Appliances", "Television"),
    "Refrigerator": ("Home Appliances", "Refrigerator"),
    "Computer Mouse": ("Consumer Electronics", "Computer Mouse"),
    "Lipstick": ("Beauty & Personal Care", "Lipstick"),
    "Skincare": ("Beauty & Personal Care", "Skincare"),
    "Perfume": ("Beauty & Personal Care", "Perfume"),
    "Jewelry": ("Fashion & Accessories", "Jewelry"),
    "Eyewear": ("Fashion & Accessories", "Eyewear"),
    "Women's Fashion": ("Fashion & Accessories", "Women's Fashion"),
    "Men's Fashion": ("Fashion & Accessories", "Men's Fashion"),
    "School Uniform": ("Fashion & Accessories", "School Uniform"),
    "Stationery": ("Education & Office Supplies", "Stationery"),
    "Early Childhood Education": ("Education & Campus", "Early Childhood Education"),
    "Housing": ("Housing & Real Estate", "Rental Housing"),
    "Real Estate": ("Housing & Real Estate", "Real Estate"),
    "Photography": ("Arts, Media & Culture", "Photography"),
    "Literature & Quotes": ("Arts, Media & Culture", "Literature & Quotations"),
    "Public Welfare": ("Public Affairs & Community", "Public Welfare"),
    "Brand Identity": ("Advertising, Branding & Media", "Brand Identity"),
    "Achievement Recognition": ("Business & Professional Services", "Achievement Recognition"),
}


ACADEMIC_DOMAINS = {
    "Computer Vision": "Computer Science & Artificial Intelligence",
    "AI Agents": "Computer Science & Artificial Intelligence",
    "Generative AI": "Computer Science & Artificial Intelligence",
    "Artificial Intelligence": "Computer Science & Artificial Intelligence",
    "Computer Science & AI": "Computer Science & Artificial Intelligence",
    "Scientific Machine Learning": "Computer Science & Artificial Intelligence",
    "Cybersecurity": "Computer Science & Artificial Intelligence",
    "Electronic Design Automation": "Engineering & Technology",
    "Optical Communications": "Engineering & Technology",
    "Medical Imaging": "Medicine & Health Sciences",
    "Medicine & Healthcare": "Medicine & Health Sciences",
    "Neuroscience": "Medicine & Health Sciences",
    "Computational Biology": "Life Sciences",
    "Life Sciences": "Life Sciences",
    "Earth & Environmental Sciences": "Earth & Environmental Sciences",
    "Agricultural Sciences": "Agricultural Sciences",
    "Chemistry": "Physical & Chemical Sciences",
    "Physics & Astronomy": "Physical & Chemical Sciences",
    "Mathematics & Statistics": "Mathematics & Statistics",
    "Economics & Finance": "Economics, Finance & Management",
    "Business & Management": "Economics, Finance & Management",
    "Operations Research": "Economics, Finance & Management",
    "Social Sciences": "Social Sciences & Humanities",
    "Psychology & Behavioral Science": "Social Sciences & Humanities",
    "Political Science & Public Policy": "Social Sciences & Humanities",
    "Communication & Media Studies": "Social Sciences & Humanities",
    "Humanities & Arts": "Social Sciences & Humanities",
    "Law & Criminal Justice": "Law & Public Policy",
    "Engineering & Technology": "Engineering & Technology",
    "Interdisciplinary Studies": "Interdisciplinary Studies",
    "Research": "Interdisciplinary Studies",
}


FALLBACKS = {
    "Beauty & Skincare": ("Beauty & Personal Care", "Beauty & Skincare Collection"),
    "Beauty Services": ("Beauty & Personal Care", "Beauty Services"),
    "Fashion & Accessories": ("Fashion & Accessories", "Fashion & Accessories Collection"),
    "Food & Beverage": ("Food & Beverage", "Food & Dining"),
    "Food & Grocery": ("Food & Grocery", "Food & Grocery Collection"),
    "Education": ("Education & Campus", "General Education"),
    "Travel & Tourism": ("Travel & Tourism", "Travel & Destination"),
    "Parenting & Childcare": ("Parenting & Family", "Parenting & Childcare"),
    "Household Goods": ("Home & Living", "Household Goods"),
    "Home & Interior": ("Home & Living", "Home Interior & Furniture"),
    "Sports & Fitness": ("Sports & Fitness", "General Fitness"),
    "Healthcare": ("Medicine & Healthcare", "General Health & Wellness"),
    "Pets": ("Pets & Animal Care", "Pet Care"),
    "Flowers & Pets": ("Pets, Flowers & Gardening", "Flowers & Pet Lifestyle"),
    "Internet & Technology": ("Technology & Digital Services", "Internet Technology"),
    "Finance & Insurance": ("Finance & Insurance", "Financial Services"),
    "Industrial Equipment": ("Industrial Products & Services", "Industrial Equipment"),
    "Local Services": ("Local & Professional Services", "Local Services"),
    "Government & Public Affairs": ("Public Affairs & Community", "Government & Public Affairs"),
    "Advertising & Media": ("Advertising, Branding & Media", "Advertising & Media"),
    "Entertainment": ("Arts, Media & Culture", "Entertainment"),
    "Lifestyle": ("Lifestyle & Culture", "Everyday Lifestyle"),
    "General": ("General Communication", "General Topic"),
    "General Communication": ("General Communication", "General Announcement"),
    "Holidays & Festivals": ("Holidays & Celebrations", "General Holiday Celebration"),
    "Events & Celebrations": ("Events & Celebrations", "General Event"),
}


SCENARIO_MAP = {
    "E-commerce Design": "E-commerce & Retail Marketing",
    "Retail Campaign": "E-commerce & Retail Marketing",
    "Storefront Advertising": "E-commerce & Retail Marketing",
    "Brand Campaign": "Brand & Marketing Communication",
    "Product Launch": "Brand & Marketing Communication",
    "Social Media": "Social Media Publishing",
    "Personal": "Lifestyle & Personal Communication",
    "Business": "Corporate & Workplace Communication",
    "Internal Communication": "Corporate & Workplace Communication",
    "Corporate Reporting": "Corporate & Workplace Communication",
    "Strategy": "Corporate & Workplace Communication",
    "Sales": "Sales & Client Communication",
    "Public Information": "Public Information & Civic Communication",
    "Education": "Education & Campus Communication",
    "Course Material": "Education & Campus Communication",
    "Training": "Education & Training Communication",
    "Event": "Event & Celebration Communication",
    "Nonprofit Campaign": "Nonprofit & Public-interest Communication",
    "Travel Campaign": "Travel & Destination Marketing",
    "Real Estate Marketing": "Real Estate Marketing & Sales",
    "Restaurant": "Hospitality & Food Service Communication",
    "Editorial": "Editorial & Publishing",
    "Academic": "Academic Research Communication",
    "Research Presentation": "Academic Research Communication",
    "Scholarly Poster": "Academic Research Communication",
    "Product": "Product Design & User Experience",
    "Entertainment": "Entertainment Promotion",
    "General": "General-purpose Communication",
}


PURPOSE_MAP = {
    "Product Promotion": "Product Promotion & Sales",
    "E-commerce Main Image": "E-commerce Product Main Image",
    "Price Promotion": "Price & Discount Promotion",
    "Live Stream Promotion": "Live-commerce Promotion",
    "Seasonal Campaign Promotion": "Seasonal Sales Campaign",
    "Coupon Promotion": "Coupon & Voucher Promotion",
    "Xiaohongshu Cover": "Xiaohongshu Content Cover",
    "Xiaohongshu Inner Page": "Xiaohongshu Content Page",
    "Xiaohongshu Full-screen Announcement": "Xiaohongshu Full-screen Announcement",
    "WeChat Post Graphic": "WeChat Article Graphic",
    "WeChat Moments Graphic": "WeChat Moments Promotion",
    "Storytelling": "Storytelling & Content Sharing",
    "Photo Sharing": "Photo Story Sharing",
    "Holiday Greeting": "Holiday Greeting & Blessing",
    "Birthday Greeting": "Birthday Greeting & Celebration",
    "Daily Greeting": "Daily Greeting & Inspiration",
    "Brand Awareness": "Brand Awareness Campaign",
    "Announcement": "Public Notice & Announcement",
    "Knowledge Summary": "Educational Knowledge Summary",
    "Recruitment": "Job Vacancy Promotion",
    "Information Summary": "Information Summary & Introduction",
    "Festival Invitation": "Event Invitation",
    "Achievement Recognition": "Achievement Announcement & Recognition",
    "Social Awareness": "Public-interest Awareness Campaign",
    "Self Introduction": "Personal Profile Introduction",
    "Quote Poster": "Quotation & Literary Expression",
    "Destination Promotion": "Travel Destination Promotion",
    "Property Listing": "Property Listing Promotion",
    "Teaching": "Teaching & Learning Material",
    "Data Reporting": "Data Analysis & Reporting",
    "Cover Identity": "Brand Identity Presentation",
}


HOLIDAY_DOMAINS = {"Holidays & Celebrations", "Traditional Culture & Seasonal Events"}


def source_title(metadata):
    content = str(metadata.get("content") or "")
    match = re.search(r"The source title is [“\"]([^”\"]+)[”\"]", content)
    return match.group(1).strip() if match else ""


def evidence_text(metadata):
    content = str(metadata.get("content") or "")
    title = source_title(metadata)
    if title:
        tail = content.split("Source keywords:", 1)[1] if "Source keywords:" in content else ""
        text = f"{title} {tail} {' '.join(metadata.get('content_keywords', []))}"
    else:
        text = json.dumps([
            content, metadata.get("content_keywords", []), metadata.get("subtype", ""),
            metadata.get("domain", ""), metadata.get("purpose", ""),
        ], ensure_ascii=False)
    text = text.casefold()
    # These describe a canvas/device mockup, not the depicted subject.
    text = re.sub(r"iphone锁屏|手机锁屏|全屏手机海报|手机全屏海报|竖版手机海报|横版手机海报|手机海报|电脑界面|电脑页面|电脑桌面", " ", text)
    return " ".join(text.split())


def infer_domain_subject(metadata):
    text = evidence_text(metadata)
    for chinese, english in SOLAR_TERMS:
        if chinese in text or english.casefold() in text:
            return "Traditional Culture & Seasonal Events", english
    for pattern, domain, subject in TOPIC_RULES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return domain, subject

    old_domain = str(metadata.get("domain") or "General").strip()
    # Schema 1.2 records have already been curated into the broad Domain and
    # concrete Subject model.  Retagging must be idempotent: retain that base
    # Subject when no stronger source-title/keyword rule fires.  Refined child
    # labels keep their searchable parent in subject_path.
    if str(metadata.get("schema_version") or "") == "1.2":
        subject_path = metadata.get("subject_path")
        if isinstance(subject_path, list) and subject_path and isinstance(subject_path[0], str):
            existing_subject = subject_path[0].strip()
        else:
            existing_subject = re.split(
                r"\s+—\s+|\s+·\s+Reference Set\s+\d+$",
                str(metadata.get("subject") or "").strip(),
                maxsplit=1,
            )[0]
        if old_domain and existing_subject:
            return old_domain, existing_subject
    if old_domain in EXACT_DOMAIN_MAP:
        return EXACT_DOMAIN_MAP[old_domain]
    if old_domain in ACADEMIC_DOMAINS:
        broad = ACADEMIC_DOMAINS[old_domain]
        subject = old_domain if old_domain != broad else f"General {old_domain} Research"
        return broad, subject
    visual_type = str(metadata.get("type") or "")
    if old_domain in {"General", "Lifestyle", "Consumer Electronics"}:
        if visual_type == "Mobile UI":
            return "Software & Digital Products", "Mobile Application Interface"
        if visual_type == "Web UI":
            return "Software & Digital Products", "Website Interface"
        if visual_type == "Dashboard":
            return "Software & Digital Products", "Analytics Dashboard"
        if visual_type == "Logo":
            return "Advertising, Branding & Media", "Brand Identity"
    if old_domain in FALLBACKS and old_domain not in {"Consumer Electronics", "Lifestyle", "General"}:
        return FALLBACKS[old_domain]
    old_purpose = str(metadata.get("purpose") or "")
    old_scenario = str(metadata.get("scenario") or "")
    contextual_fallbacks = {
        "Daily Greeting": ("Lifestyle & Culture", "Daily & Monthly Inspiration"),
        "Holiday Greeting": ("Holidays & Celebrations", "General Holiday Greeting"),
        "Birthday Greeting": ("Events & Celebrations", "Birthday Celebration"),
        "Recruitment": ("Careers & Employment", "Job Recruitment"),
        "Knowledge Summary": ("Education & General Knowledge", "General Knowledge Topic"),
        "Announcement": ("General Communication", "Public Notice"),
        "Employee Care": ("Business & Professional Services", "Employee Care"),
        "Achievement Recognition": ("Business & Professional Services", "Achievement Recognition"),
        "Self Introduction": ("Lifestyle & Culture", "Personal Profile"),
        "Photo Sharing": ("Arts, Media & Culture", "Photo Story"),
        "Festival Invitation": ("Events & Celebrations", "General Event Invitation"),
        "Social Awareness": ("Public Affairs & Community", "Public-interest Awareness"),
    }
    generic_old_domain = old_domain in GENERIC_OLD_DOMAINS or old_domain in {"General", "Lifestyle"}
    if generic_old_domain and old_purpose in contextual_fallbacks:
        return contextual_fallbacks[old_purpose]
    if generic_old_domain and old_purpose in {
        "Product Promotion", "Price Promotion", "E-commerce Main Image", "Product Feature Introduction",
        "Coupon Promotion", "Live Stream Promotion", "Seasonal Campaign Promotion",
    }:
        return "Retail & Consumer Goods", "General Merchandise Promotion"
    if generic_old_domain and old_scenario in {"Social Media", "Xiaohongshu", "Douyin"}:
        return "Lifestyle & Culture", "Social Media Lifestyle Content"
    if old_domain not in GENERIC_OLD_DOMAINS and old_domain not in {"General", "Lifestyle"}:
        scenario = str(metadata.get("scenario") or "")
        if "Travel" in old_domain or "Tourism" in old_domain:
            return "Travel & Tourism", old_domain
        if any(term in old_domain for term in ("Food", "Tea", "Coffee", "Bakery", "Cake")):
            return "Food & Beverage", old_domain
        if any(term in old_domain for term in ("Fashion", "Dress", "Apparel", "Shoes", "Bag")):
            return "Fashion & Accessories", old_domain
        if "Academic" in scenario or metadata.get("type") == "Data Visualization":
            return "Interdisciplinary Studies", old_domain
        return "Lifestyle & Culture", old_domain
    if old_domain == "Consumer Electronics":
        # Most legacy matches came from the format phrase “手机海报”; do not preserve that false signal.
        return "General Communication", "General Topic"
    return FALLBACKS.get(old_domain, ("General Communication", "General Topic"))


def normalize_context(metadata, domain, subject):
    old_scenario = str(metadata.get("scenario") or "General")
    old_purpose = str(metadata.get("purpose") or "Information Summary")
    text = evidence_text(metadata)

    if subject == "Back-to-School Season":
        if re.search(r"攻略|指南|清单|必备", text):
            purpose = "Back-to-School Guide"
        elif re.search(r"通知|公告|开学安排", text):
            purpose = "School Opening Announcement"
        elif re.search(r"祝福|问候", text):
            purpose = "School Opening Greeting"
        elif re.search(r"招生|培训|报名", text):
            purpose = "School Enrollment Promotion"
        else:
            purpose = "School Opening Promotion"
        return "Education & Campus Communication", purpose

    if domain == "Careers & Employment":
        purpose = "Campus Recruitment Promotion" if subject == "Campus Recruitment" else PURPOSE_MAP.get(old_purpose, "Career Information & Promotion")
        return "Recruitment & Employer Branding", purpose

    workplace_purposes = {
        "Employee Onboarding": "Employee Welcome & Onboarding",
        "Work Summary & Performance Review": "Work Summary & Performance Reporting",
        "Achievement Recognition": "Achievement Announcement & Recognition",
        "Team Building": "Employee Event Communication",
        "Corporate Profile": "Corporate Profile Introduction",
    }
    if subject in workplace_purposes:
        return "Corporate & Workplace Communication", workplace_purposes[subject]

    if domain in HOLIDAY_DOMAINS:
        sales_purposes = {
            "Product Promotion", "Price Promotion", "Seasonal Campaign Promotion", "Coupon Promotion",
            "E-commerce Main Image", "Live Stream Promotion", "Product Feature Introduction",
            "Product Promotion & Sales", "Price & Discount Promotion", "Seasonal Sales Campaign",
            "Coupon & Voucher Promotion", "E-commerce Product Main Image", "Live-commerce Promotion",
        }
        if old_purpose in sales_purposes or old_scenario in {
            "E-commerce Design", "Retail Campaign", "Storefront Advertising",
            "E-commerce & Retail Marketing",
        }:
            return "E-commerce & Retail Marketing", "Seasonal Sales Campaign"
        if old_purpose in {"Announcement", "Public Notice & Announcement", "Holiday Schedule Announcement"} or re.search(r"放假通知|假期通知", text):
            return "Public Information & Civic Communication", "Holiday Schedule Announcement"
        purpose = "Seasonal Greeting & Cultural Promotion" if domain == "Traditional Culture & Seasonal Events" else "Holiday Greeting & Celebration"
        return "Holiday & Seasonal Communication", purpose

    if subject in {"Birthday Celebration", "Wedding Celebration"}:
        purpose = "Birthday Greeting & Celebration" if subject.startswith("Birthday") else "Wedding Invitation & Celebration"
        return "Event & Celebration Communication", purpose

    if metadata.get("type") == "Data Visualization":
        return old_scenario, PURPOSE_MAP.get(old_purpose, old_purpose)

    scenario = SCENARIO_MAP.get(old_scenario, old_scenario)
    purpose = PURPOSE_MAP.get(old_purpose, old_purpose)
    if scenario == "Douyin":
        scenario = "Douyin Content Publishing"
    elif scenario == "Xiaohongshu":
        scenario = "Xiaohongshu Content Publishing"
    if not scenario or scenario in {"Personal", "General"}:
        scenario = "General-purpose Communication"
    if not purpose or purpose in {"Storytelling", "Information Summary"}:
        purpose = "General Information & Storytelling"
    return scenario, purpose


def ascii_tag(value):
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")


def retag_metadata(metadata):
    updated = dict(metadata)
    old_domain = str(metadata.get("domain") or "")
    old_purpose = str(metadata.get("purpose") or "")
    domain, subject = infer_domain_subject(metadata)
    scenario, purpose = normalize_context(metadata, domain, subject)
    updated.update({
        "schema_version": "1.2",
        "scenario": scenario,
        "purpose": purpose,
        "domain": domain,
        "subject": subject,
    })

    stale = {ascii_tag(old_domain), ascii_tag(old_purpose), "general"}
    keywords = [value for value in metadata.get("content_keywords", []) if value not in stale]
    preferred = [ascii_tag(subject), ascii_tag(domain), ascii_tag(purpose)]
    updated["content_keywords"] = list(dict.fromkeys([value for value in preferred + keywords if value]))[:8]

    title = source_title(metadata)
    if title:
        content = str(metadata.get("content") or "")
        keyword_tail = f" Source keywords:{content.split('Source keywords:', 1)[1]}" if "Source keywords:" in content else ""
        updated["content"] = (
            f"A {str(metadata.get('type', 'visual')).lower()} for {purpose.lower()} in {domain}, "
            f"focused on {subject}. The source title is “{title}”.{keyword_tail}"
        ).strip()
    return updated
