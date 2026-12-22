#!/usr/bin/env python3
"""Migrate every Template Skill to schema 1.2 and the seven-facet catalog."""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from archive_template import TEMPLATE_SKILL_FILENAME, find_or_add, norm, refresh_generated_skill
from taxonomy_rules import ascii_tag, evidence_text, retag_metadata
from library_paths import (archive_lock, checked_child, configure_utf8, install_new, metadata_files,
                           template_directory, template_paths_by_id)


SCHEMA_VERSION = "5.0"
METADATA_VERSION = "1.2"
SUBJECT_EVIDENCE_PATH = Path(__file__).resolve().parents[1] / "references" / "subject-evidence.json"


def load_subject_evidence():
    if not SUBJECT_EVIDENCE_PATH.is_file():
        return {}, {}
    try:
        payload = json.loads(SUBJECT_EVIDENCE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, {}
    result = {}
    for section, values in payload.items():
        if section == "schema_version" or not isinstance(values, dict):
            continue
        for template_id, text in values.items():
            if isinstance(template_id, str) and isinstance(text, str) and text.strip():
                result.setdefault(template_id, []).append(text.strip())
    combined = {key: " ".join(values) for key, values in result.items()}
    translations = dict(payload.get("source_title_translation", {}))
    topic_translations = payload.get("subject_topic_translation", {})
    if isinstance(topic_translations, dict):
        translations.update(topic_translations)
    return combined, translations


SUBJECT_EVIDENCE, SOURCE_TITLE_TRANSLATIONS = load_subject_evidence()
SAMPLE_SUBJECTS = {
    "Apple iPhone", "Smartphone", "Laptop Computer", "Headphones",
    "Consumer Electronics Collection", "Back-to-School Season",
}

DETAIL_RULES = (
    (r"对比|横评|comparison", "Comparison"),
    (r"测评|评测|review", "Review"),
    (r"推荐|安利|种草|好物|recommend", "Recommendations"),
    (r"攻略|指南|guide", "Guide"),
    (r"清单|必备|checklist|essentials", "Checklist & Essentials"),
    (r"教程|技巧|怎么|如何|tutorial|tips", "Tips & Tutorial"),
    (r"科普|知识|百科|knowledge", "Knowledge Explainer"),
    (r"通知|公告|notice|announcement", "Notice & Announcement"),
    (r"祝福|问候|greeting|blessing", "Greeting & Blessing"),
    (r"优惠|折扣|满减|促销|sale|discount", "Discount Promotion"),
    (r"新品|上新|发布|launch", "New Product Launch"),
    (r"直播|live stream", "Live-commerce"),
    (r"招聘|招募|recruit", "Recruitment"),
    (r"邀请|invitation", "Invitation"),
    (r"穿搭|outfit", "Outfit Styling"),
    (r"晒单|反馈|testimonial", "Customer Feedback"),
    (r"拍照|摄影|晒照|photo", "Photo Story"),
    (r"日签|月签|早安|晚安|daily greeting", "Daily Inspiration"),
    (r"金句|语录|quote", "Quotation"),
    (r"产品展示|商品展示|product", "Product Showcase"),
)

# Real content distinctions used after the broad Subject has been inferred.  These
# are intentionally readable taxonomy labels, not identifiers or numbered shards.
SEMANTIC_REFINEMENT_RULES = (
    # Civic commemorations and public communication.
    (r"五四青年节|青年节|youth day", "Youth Day"),
    (r"建党节|七一建党|cpc founding day", "CPC Founding Day"),
    (r"建军节|八一建军|army day", "Army Day"),
    (r"烈士纪念日|martyrs?' day", "Martyrs' Day"),
    (r"抗战胜利|胜利纪念日|victory day", "Victory Day"),
    (r"国家宪法日|constitution day", "Constitution Day"),
    (r"国家安全教育日|national security education", "National Security Education"),
    (r"学雷锋|志愿服务|志愿者", "Volunteer Service"),
    (r"党建|党史|党课", "Party Building Education"),
    (r"廉政|反腐|廉洁", "Integrity & Anti-corruption"),
    (r"文明城市|文明社区|文明实践", "Civic Culture Campaign"),
    (r"扫黑除恶|反诈|防诈骗", "Public Safety Campaign"),
    (r"法治|普法|法律宣传", "Legal Awareness Campaign"),
    (r"环保|环境日|垃圾分类|低碳", "Environmental Awareness"),

    # New Year and holiday subtopics.
    (r"除夕|年夜饭|团圆饭", "New Year's Eve Reunion"),
    (r"初一|大年初一", "First Day of Chinese New Year"),
    (r"初二|大年初二", "Second Day of Chinese New Year"),
    (r"初三|大年初三", "Third Day of Chinese New Year"),
    (r"初四|大年初四", "Fourth Day of Chinese New Year"),
    (r"初五|大年初五|迎财神", "Fifth Day & God of Wealth"),
    (r"初六|大年初六", "Sixth Day of Chinese New Year"),
    (r"初七|大年初七|人日", "Seventh Day of Chinese New Year"),
    (r"初八|大年初八", "Eighth Day of Chinese New Year"),
    (r"开工大吉|开门红|返工|复工", "Business Reopening"),
    (r"拜年|新年祝福|春节祝福", "New Year Greetings"),
    (r"红包|压岁钱", "Red Envelope Promotion"),
    (r"年货|年货节", "New Year Shopping"),
    (r"龙年|龙元素", "Year of the Dragon"),
    (r"蛇年|蛇元素", "Year of the Snake"),
    (r"兔年|兔元素", "Year of the Rabbit"),
    (r"虎年|虎元素", "Year of the Tiger"),
    (r"520", "May 20 Romance Campaign"),
    (r"七夕", "Qixi Festival"),
    (r"白色情人节", "White Day"),
    (r"圣诞平安夜|平安夜", "Christmas Eve"),

    # Retail products, services, and offer mechanics.
    (r"抽奖|开奖|幸运奖", "Prize Draw"),
    (r"团购|拼团", "Group Buying"),
    (r"秒杀|限时抢购|限时优惠", "Limited-time Sale"),
    (r"满减|满赠|满额", "Spend-and-save Offer"),
    (r"优惠券|领券", "Coupon Offer"),
    (r"清仓|清货", "Clearance Sale"),
    (r"会员日|会员专享", "Member-exclusive Offer"),
    (r"预售|预约", "Pre-sale Campaign"),
    (r"新品|上新|首发", "New Product Launch"),
    (r"直播预告|直播间|直播带货", "Live-commerce Event"),
    (r"美甲|美睫|种睫毛", "Nail & Eyelash Services"),
    (r"美容院|美容美体|美容美业", "Beauty Salon Services"),
    (r"医美|皮肤管理", "Aesthetic Treatment Services"),
    (r"美发|理发|烫发|染发", "Hair Salon Services"),
    (r"脱毛", "Hair Removal Services"),
    (r"植发|防脱发|脱发", "Hair Loss Care"),
    (r"口红|唇膏", "Lip Makeup"),
    (r"面膜", "Facial Mask"),
    (r"防晒", "Sun Care"),
    (r"气垫|粉底|底妆", "Complexion Makeup"),
    (r"香水|香氛", "Fragrance"),
    (r"汉堡", "Burger"),
    (r"火锅", "Hot Pot"),
    (r"烧烤|烤肉", "Barbecue"),
    (r"奶茶|茶饮", "Tea Beverage"),
    (r"咖啡", "Coffee"),
    (r"蛋糕|甜品|甜点", "Cake & Dessert"),
    (r"零食", "Snack Foods"),
    (r"生鲜|水果|蔬菜", "Fresh Produce"),

    # Xiaohongshu, education, work, and lifestyle topics.
    (r"星座|运势|水逆", "Astrology & Horoscopes"),
    (r"书单|好书|读书|阅读", "Book Recommendations"),
    (r"女性成长|自我成长|个人成长", "Personal Growth"),
    (r"打工人|职场|上班", "Workplace Life"),
    (r"梗图|表情包|趣味梗", "Humor & Memes"),
    (r"情绪|焦虑|内耗|治愈|心理", "Emotional Wellbeing"),
    (r"恋爱|爱情|情侣|脱单", "Relationships & Dating"),
    (r"日常用语.*韩语|韩语", "Korean Language Learning"),
    (r"日常用语.*英语|英语", "English Language Learning"),
    (r"日常用语.*日语|日语", "Japanese Language Learning"),
    (r"考公|公务员考试", "Civil Service Exam Preparation"),
    (r"考研|研究生考试", "Postgraduate Exam Preparation"),
    (r"高考|中考|备考|考试", "Exam Preparation"),
    (r"错题|刷题|学习方法|复习", "Study Skills"),
    (r"选专业|专业选择|专业方向", "Academic Major Selection"),
    (r"实习|校招|求职|面试|简历", "Career Preparation"),
    (r"租房|房东|房源|中介", "Rental Housing"),
    (r"饮食|营养|食谱|减脂餐", "Nutrition & Healthy Eating"),
    (r"失眠|睡眠|睡不着", "Sleep Health"),
    (r"健身|瑜伽|减脂|运动", "Fitness & Exercise"),
    (r"育儿|带娃|宝宝|母婴", "Parenting & Childcare"),
    (r"旅行|旅游|攻略|景点", "Travel Guide"),
    (r"摄影|拍照|修图|晒照", "Photography & Photo Editing"),
    (r"文案|金句|语录|句子|摘抄", "Writing & Quotations"),
    (r"护肤|美妆|化妆", "Beauty & Skincare"),
    (r"穿搭|服装|女装|男装", "Fashion & Styling"),
    (r"宠物|猫|狗", "Pet Care"),

    # Recurring greeting and workplace distinctions.
    (r"一月你好|1月你好|一月月签", "January Greeting"),
    (r"二月你好|2月你好|二月月签", "February Greeting"),
    (r"三月你好|3月你好|三月月签", "March Greeting"),
    (r"四月你好|4月你好|四月月签", "April Greeting"),
    (r"五月你好|5月你好|五月月签", "May Greeting"),
    (r"六月你好|6月你好|六月月签", "June Greeting"),
    (r"七月你好|7月你好|七月月签", "July Greeting"),
    (r"八月你好|8月你好|八月月签", "August Greeting"),
    (r"九月你好|9月你好|九月月签", "September Greeting"),
    (r"十月你好|10月你好|十月月签", "October Greeting"),
    (r"十一月你好|11月你好|十一月月签", "November Greeting"),
    (r"十二月你好|12月你好|十二月月签", "December Greeting"),
    (r"早安|清晨", "Good Morning"),
    (r"午安|下午好", "Good Afternoon"),
    (r"晚安|夜晚", "Good Night"),
    (r"周末", "Weekend Greeting"),
    (r"周一|星期一", "Monday Motivation"),
    (r"述职", "Performance Review"),
    (r"年终总结|年度总结", "Annual Work Summary"),
    (r"季度总结|季度复盘", "Quarterly Review"),
    (r"直播.*(?:喜报|战报|业绩)|(?:喜报|战报|业绩).*直播", "Live-stream Sales Achievement"),
    (r"房地产.*(?:喜报|战报|业绩)|(?:喜报|战报|业绩).*房地产", "Real Estate Sales Achievement"),
    (r"保险|人寿", "Insurance Sales Achievement"),
    (r"汽车.*销售|汽车经销", "Automotive Sales Achievement"),
    (r"销售冠军|销冠|销售之星|风云榜", "Sales Champion Recognition"),
    (r"团队表彰|团体表彰|优秀团队|团队销售", "Team Achievement"),
    (r"优秀员工|员工表彰|个人表彰", "Individual Employee Recognition"),
    (r"优秀学生|考试进步|成绩优异|高校评比|学校.*评比", "Academic Achievement"),
    (r"收购|并购", "Merger & Acquisition Milestone"),
    (r"转正", "Employee Confirmation"),
    (r"年会.*表彰|表彰大会", "Recognition Ceremony"),
    (r"亚运|奥运|运动会", "Sports Achievement"),
    (r"专利|技术创新", "Innovation & Patent Achievement"),
    (r"劳模", "Model Worker Recognition"),
    (r"志愿者|逆行者|防疫优秀", "Public Service Recognition"),
    (r"年度销售", "Annual Sales Achievement"),
    (r"季度销售|季度优秀", "Quarterly Achievement"),
    (r"年中.*业绩", "Mid-year Performance"),
    (r"喜报|业绩战报", "Performance Achievement"),
)

AUDIENCE_RULES = (
    (r"学生|同学|大学生|新生", "For Students"),
    (r"儿童|孩子|小朋友|少儿", "For Children"),
    (r"女性|女生|女孩|宝妈", "For Women"),
    (r"男性|男士|男生", "For Men"),
    (r"老人|老年|长辈", "For Older Adults"),
    (r"家长|父母|亲子", "For Parents & Families"),
    (r"教师|老师", "For Teachers"),
    (r"员工|职员|团队", "For Employees & Teams"),
    (r"求职者|应届生", "For Job Seekers"),
    (r"消费者|顾客|客户", "For Customers"),
)

GENERIC_DETAIL_TAGS = {
    "headline_text", "supporting_visual", "information_block", "information_blocks",
    "caption_text", "social_post", "call_to_action", "decorative_motif", "decorative_graphics",
    "body_copy", "message", "event_details", "event_information", "offer_message",
    "product_hero", "photo_collage", "presentation_deck", "video_cover", "greeting_text",
    "content_slide", "cover_slide", "social_media_layout", "social_media_post", "hero_subject", "poster_headline",
    "supporting_accents", "multi_slide_deck", "centered_composition", "hero_layout",
    "holidays_celebrations", "seasonal_sales_campaign", "holiday_greeting_celebration",
    "valentines_day", "women_s_day", "womens_day", "qixi_festival", "may_20",
    "chinese_new_year", "mid_autumn_festival", "christmas", "national_day",
}

# Specific content cues are evaluated before generic intents.  They describe the
# advertised item, discussed topic, audience need, occasion, or communication
# subtype; none is a visual-style, layout, color, density, or mechanical bucket.
# Rules are ordered from the most specific cue to a broader fallback.
CONTENT_SUBJECT_RULES = (
    # Presentation-cover topics recovered through local OCR.
    (r"年度工作会议|annual work meeting", "Annual Work Meeting"),
    (r"multi-agent llm|multi agent llm|multi-agent ai", "Multi-agent AI Research"),
    (r"advanced data analysis research", "Data Analysis Research"),
    (r"memoria presentacion tfm|desglose de la publicacion|coherencia editorial", "Editorial Design Thesis"),
    (r"future worth building|sustainable value for generations", "Sustainable Future Strategy"),
    (r"interior studio|designing timeless spaces", "Interior Design Studio"),
    (r"culture shapes everything|ideas, identities and inspiration", "Culture & Identity Study"),
    (r"power of art.*power of community|art connects us.*community", "Art & Community Program"),
    (r"intersection of culture, design, and experience|culture in context.*experience in focus", "Culture & Experience Study"),
    (r"curated look at design, culture|design, culture.*ideas.*context.*perspective", "Design & Culture Study"),
    (r"signal brand.*crafted with intention", "Brand Studio Profile"),
    (r"papertrail studio|the collective.*crafted with intention", "Creative Studio Profile"),
    (r"culture, identity and craft", "Culture, Identity & Craft"),
    (r"art, materiality and space", "Art, Materiality & Space"),
    (r"curated perspectives.*timeless inspiration", "Curated Ideas Portfolio"),
    (r"bauu?hans|brand heritage.*design philosophy|heritage\. vision\. future", "Design Heritage"),
    (r"2046.*memories fade|memories fade.*stories remain", "Future Memory Concept"),
    (r"artistic thinking.*timeless vision|timeless ideas.*thoughtfully designed", "Creative Ideas Portfolio"),
    (r"monthly june.*highlights|june 20\d\d highlights", "Monthly Highlights"),
    (r"quarterly business review|q[1-4].{0,12}business review", "Quarterly Business Review"),
    (r"annual report|year in review|年度报告|年度总结", "Annual Report"),
    (r"sustainability report|esg report|可持续发展报告", "Sustainability Report"),
    (r"market intelligence|market research|市场研究|市场洞察", "Market Intelligence Report"),
    (r"industry report|行业报告|行业洞察", "Industry Research Report"),
    (r"research report|consulting report|研究报告", "Research Report"),
    (r"financial report|financial performance|财务报告|财务分析", "Financial Performance Report"),
    (r"investment report|投资报告|investment strategy", "Investment Strategy"),
    (r"sales report|sales performance|销售报告|销售业绩", "Sales Performance Report"),
    (r"marketing report|marketing analysis|营销报告|营销分析", "Marketing Performance Report"),
    (r"project report|项目报告|项目汇报", "Project Report"),
    (r"project plan|project proposal|项目计划|项目方案", "Project Plan"),
    (r"business plan|商业计划", "Business Plan"),
    (r"strategic plan|strategy plan|战略规划|战略计划", "Strategic Plan"),
    (r"product roadmap|产品路线图", "Product Roadmap"),
    (r"decision brief|board advisory|board of directors", "Board Decision Brief"),
    (r"company profile|corporate profile|公司介绍|企业介绍", "Company Profile"),
    (r"brand profile|brand story|品牌介绍|品牌故事", "Brand Profile"),
    (r"agency profile|creative agency|design agency", "Creative Agency Profile"),
    (r"studio profile|creative studio|design studio", "Creative Studio Profile"),
    (r"portfolio|作品集", "Creative Portfolio"),
    (r"pitch deck|investor presentation|融资路演|投资者介绍", "Investor Pitch Deck"),
    (r"sales pitch|sales proposal|销售提案", "Sales Proposal"),
    (r"training program|training course|培训课程|培训方案", "Training Program"),
    (r"lesson plan|课堂教学|课程教学", "Lesson Plan"),
    (r"academic research|thesis|dissertation|学术研究|论文答辩", "Academic Research Presentation"),
    (r"technology report|technology trends|科技报告|科技趋势", "Technology Trends Report"),
    (r"artificial intelligence|\bai\b|人工智能|智能科技", "Artificial Intelligence Presentation"),
    (r"digital transformation|数字化转型|digital future", "Digital Transformation"),
    (r"cybersecurity|cyber security|information security|网络安全", "Cybersecurity Presentation"),
    (r"data analytics|data intelligence|big data|数据分析|大数据", "Data Analytics Presentation"),
    (r"software|cloud computing|云计算|软件服务", "Software & Cloud Technology"),
    (r"robotics|robot|机器人", "Robotics Presentation"),
    (r"smart city|智慧城市", "Smart City Development"),
    (r"smart manufacturing|智能制造|industrial automation", "Smart Manufacturing"),
    (r"construction|contracting|建筑工程|工程建设", "Construction Company Profile"),
    (r"real estate|property development|房地产|地产项目", "Real Estate Presentation"),
    (r"architecture|architectural|建筑设计", "Architecture Presentation"),
    (r"interior design|室内设计|home design", "Interior Design Presentation"),
    (r"automotive|electric vehicle|vehicles|汽车|新能源汽车", "Automotive Industry Presentation"),
    (r"energy transition|renewable energy|clean energy|新能源|能源转型", "Clean Energy Transition"),
    (r"environment|climate|low carbon|环保|气候|低碳", "Environmental Sustainability"),
    (r"circular economy|循环经济|zero waste", "Circular Economy"),
    (r"agriculture|farming|农业|农产品", "Agriculture Presentation"),
    (r"healthcare|medical|medicine|医疗|医药", "Healthcare Presentation"),
    (r"mental health|psychology|心理健康|心理学", "Mental Health Presentation"),
    (r"nutrition|healthy eating|营养健康", "Nutrition & Wellness Presentation"),
    (r"beauty|cosmetics|skincare|美妆|护肤", "Beauty Industry Presentation"),
    (r"fashion|apparel|服装|时尚产业", "Fashion Industry Presentation"),
    (r"coffee|咖啡", "Coffee Brand Presentation"),
    (r"tea fragrance|fragrance brand|香氛品牌|香水品牌", "Fragrance Brand Presentation"),
    (r"food market|food industry|食品市场|食品行业", "Food Industry Presentation"),
    (r"restaurant|餐饮品牌|餐厅", "Restaurant Brand Presentation"),
    (r"travel guide|destination|tourism|旅行手册|旅游推介", "Travel Destination Guide"),
    (r"hotel|hospitality|酒店|度假村", "Hospitality Presentation"),
    (r"pet insurance|宠物保险", "Pet Insurance Presentation"),
    (r"pet care|宠物护理|宠物健康", "Pet Care Presentation"),
    (r"insurance|保险", "Insurance Presentation"),
    (r"banking|bank |银行|金融服务", "Banking & Financial Services"),
    (r"wealth management|asset management|财富管理|资产管理", "Wealth Management"),
    (r"e-commerce|retail|电商|零售", "Retail & E-commerce Presentation"),
    (r"supply chain|logistics|供应链|物流", "Supply Chain & Logistics"),
    (r"human resources|hr strategy|人才管理|人力资源", "Human Resources Strategy"),
    (r"employee engagement|员工参与|team culture", "Employee Engagement"),
    (r"leadership|领导力|management skills", "Leadership Development"),
    (r"co-operative|cooperative|co-ops|合作社", "Cooperative Business"),
    (r"nonprofit|charity|social impact|公益组织|社会影响", "Nonprofit & Social Impact"),
    (r"community development|社区发展|communities", "Community Development"),
    (r"education|learning|school|university|教育|学习|学校|大学", "Education Presentation"),
    (r"museum|cultural heritage|文化遗产|博物馆", "Cultural Heritage Presentation"),
    (r"art exhibition|艺术展|画廊", "Art Exhibition Presentation"),
    (r"music|音乐", "Music Presentation"),
    (r"film|cinema|电影|影视", "Film & Media Presentation"),
    (r"social media|content strategy|社交媒体|内容策略", "Social Media Strategy"),
    (r"customer experience|consumer insights|客户体验|消费者洞察", "Customer Experience Strategy"),
    (r"product strategy|product development|产品策略|产品开发", "Product Strategy"),
    (r"operations|operational|运营管理", "Operations Management"),
    (r"academic year|academiejaar|学年", "Academic Year Overview"),
    (r"third-party risk|tprm|第三方风险", "Third-party Risk Management"),
    (r"relatorio anual|annual overview", "Annual Business Overview"),
    (r"smart home|智能家居", "Smart Home Ecosystem"),
    (r"e-conomy sea|digital economy|数字经济", "Digital Economy Report"),
    (r"space technology|space x|beyond earth|航天|太空", "Space Technology"),
    (r"new product|product launch|新製品|新品发布", "New Product Launch"),
    (r"people & culture|people report|组织文化", "People & Culture Report"),
    (r"research intelligence|responsible frontier", "Research Intelligence"),
    (r"communication on progress", "Sustainability Progress Report"),
    (r"creative ideas|creative services", "Creative Services Presentation"),
    (r"gen z|generation z|z世代", "Gen Z Trends"),
    (r"deepseek-ocr|optical compression|ocr research", "OCR Research"),
    (r"megatrends|mega trends", "Megatrends Report"),
    (r"proxy statement|shareholder governance", "Corporate Governance"),
    (r"keynote", "Keynote Presentation"),
    (r"editorial presentation|editorial strategy", "Editorial Strategy"),
    (r"gemini.*marketing|marketing teams.*gemini", "AI Marketing"),
    (r"ontology|ontologies", "Data Ontology"),
    (r"工作汇报|工作总结|工作展望", "Work Report"),
    (r"life cycle assessment|\blca\b", "Life Cycle Assessment"),
    (r"centradas en las personas|potenciado por ia", "Human-centered AI"),
    (r"design story|product design", "Product Design Presentation"),
    (r"strategic foresight|industry futures", "Strategic Foresight"),
    (r"cultural trend|culture.*trend|y2k trend", "Cultural Trends Report"),
    (r"project overview|project progress", "Project Status Overview"),
    (r"business update", "Business Update"),
    (r"collection 20\d\d|a/w collection|s/s collection", "Fashion Collection"),
    (r"fintech|financial technology", "Financial Technology Trends"),
    (r"workshop", "Workshop Presentation"),
    (r"lost cat|lost dog|missing pet", "Missing Pet Notice"),
    (r"market for .lemons|asymmetric information", "Economics Research"),
    (r"performance materials|materials science", "Materials Science Presentation"),
    (r"investor update|earnings presentation|quarterly report|10-q", "Investor & Earnings Report"),
    (r"letters? to shareholders", "Shareholder Letter"),
    (r"webinar|live session", "Webinar Presentation"),
    (r"consulting|advisory services", "Consulting Services"),
    (r"月度经营分析|operating analysis", "Monthly Operations Review"),
    (r"integrated customer report", "Customer Experience Report"),
    (r"年度品牌回顾|annual brand review", "Annual Brand Review"),
    (r"case study", "Business Case Study"),
    (r"partnership proposal", "Partnership Proposal"),
    (r"会社概要|会社案内", "Company Overview"),
    (r"enterprise in 20\d\d", "Future Enterprise Trends"),
    (r"tariff survey|trade tariff", "Trade Policy Survey"),
    (r"quadratic function|parabolas|二次函数", "Quadratic Functions Lesson"),
    (r"marketingplan|marketing plan|营销计划", "Marketing Plan"),
    (r"okr|objectives & key results", "OKR & Goals"),
    (r"stakeholder engagement", "Stakeholder Engagement Strategy"),
    (r"pilgrims?|hajj|umrah|朝觐", "Pilgrimage Services Report"),
    (r"overleaf|collaborative writing|latex", "Collaborative Academic Writing"),
    (r"media business|media company", "Media Company Profile"),
    (r"porcelain|ceramics|瓷器|陶瓷", "Porcelain Brand Presentation"),
    (r"talent.*on demand|creative talent", "Creative Talent Services"),
    (r"quality systems|quality management", "Quality Management"),
    (r"tea presentation|tea brand|茶品牌|茶文化", "Tea Brand Presentation"),
    (r"m&a|merger|acquisition|并购", "Mergers & Acquisitions Report"),
    (r"nvidia gtc|agentic al|physical al", "AI Technology Conference"),
    (r"investor day|capital markets day", "Investor Day Presentation"),
    (r"creative suite|creative tools", "Creative Tools Presentation"),
    (r"go viral|viral energy", "Viral Content Strategy"),
    (r"green party|political party", "Political Party Platform"),
    (r"cloud in financial services", "Financial Services Cloud"),
    (r"experience design|designing experiences", "Experience Design"),
    (r"latin america digital report", "Latin America Digital Trends"),
    (r"food, culture|food culture|recipes", "Food Culture & Recipes"),
    (r"creative direction", "Creative Direction"),
    (r"process industry|interoperability|open standards", "Industrial Interoperability"),
    (r"outdoor gear|modern explorer|step into nature", "Outdoor Gear Presentation"),
    (r"water stewardship|water-secure", "Water Stewardship Report"),
    (r"conference|universidade|symposium", "Academic Conference"),
    (r"employee onboarding|welcome to the team", "Employee Onboarding"),
    (r"bauhaus|design heritage", "Design Heritage"),
    (r"lighting solutions|照明设计", "Lighting Design Presentation"),
    (r"presentation d'entreprise", "Company Overview"),
    (r"kinfolk|daily rituals|forms of care", "Lifestyle & Wellbeing"),
    (r"calendar|monthly highlights", "Calendar & Monthly Highlights"),
    (r"perfume|savoir-faire", "Perfume Brand Presentation"),
    (r"movement|sportswear|athletic", "Active Lifestyle Brand"),
    (r"photography|moments.*light|shades of reality", "Photography Portfolio"),
    (r"oriental aesthetics|东方美学|新中式", "Oriental Lifestyle Aesthetics"),
    (r"beosound|sound system|portable.*sound", "Audio Product Presentation"),
    (r"furniture brand|home furnishings|家具品牌", "Furniture Brand Presentation"),
    (r"slow down|slow living|慢下来", "Slow Living"),
    (r"leather|皮革", "Leather Craftsmanship"),
    (r"luxury brand narrative", "Luxury Brand Story"),
    (r"future living|spaces.*nurture", "Future Living Trends"),
    (r"ethnic heritage|可佩戴|配饰", "Heritage Accessories"),
    (r"herbary|herbal|草本", "Herbal Wellness Brand"),
    (r"earthy living|natural fibres", "Natural Home Decor"),
    (r"atelier|artisanat|craftsmanship", "Artisan Brand Heritage"),
    (r"animal shelter|shelter for animals", "Animal Shelter"),
    (r"christmas wishlist", "Christmas Wishlist"),
    (r"ceo survey", "CEO Outlook Survey"),
    (r"white paper|白皮书", "Industry White Paper"),
    (r"vectoriales|linear transformations|linear algebra", "Linear Algebra Lesson"),
    (r"private equity", "Private Equity Report"),
    (r"fitness & wellness industry", "Fitness & Wellness Trends"),
    (r"work plan|工作计划", "Work Plan"),
    (r"innovation summit|创新峰会", "Innovation Summit"),
    (r"engineering.*r&d|erd pulse", "Engineering R&D Trends"),
    (r"porsche|bmw|electric by nature|electric.*performance", "Automotive Product Presentation"),
    (r"google agentspace|enterprise search.*agents|al agents", "Enterprise AI Agents"),
    (r"option pricing|option valuation|monte carlo", "Quantitative Finance Research"),
    (r"ecosystem.*restor|restoring ecosystems", "Ecosystem Restoration"),
    (r"better working world|working world", "Future of Work"),
    (r"contemporary art|contemporary artwork", "Contemporary Art Portfolio"),
    (r"low-carbon industrial process|thermal recovery", "Low-carbon Industrial Research"),
    (r"brands, platforms|brand experience", "Brand Experience Portfolio"),
    (r"gemini in looker|business intelligence", "AI Business Intelligence"),
    (r"trend intelligence", "Trend Intelligence"),
    (r"capital allocation|allocate capital", "Capital Allocation Strategy"),
    (r"connected teams", "Team Collaboration"),
    (r"sustainable living", "Sustainable Living"),
    (r"textile exchange|material change", "Sustainable Textiles"),
    (r"art.*nature.*harmony", "Art & Nature"),
    (r"spaces.*people.*purpose", "Human-centered Spaces"),
    (r"long-term thinking|long-term perspective", "Long-term Strategy"),
    (r"innovation|创新", "Innovation Strategy"),
    (r"future trends|future of|未来趋势", "Future Trends"),
    (r"business strategy|growth strategy|企业战略|增长战略", "Business Growth Strategy"),

    # Live-commerce and retail communication subtypes.
    (r"指纹锁|智能锁", "Smart Lock Promotion"),
    # Concrete seasonal-sale, event, fashion, home, and industrial subjects.
    # Keep these ahead of broad product-family and campaign-mechanic fallbacks.
    (r"(?:年货|年货节).*(?:灯笼|窗花|春联)|(?:灯笼|窗花|春联).*(?:年货|年货节)", "New Year Decoration Promotion"),
    (r"(?:年货|年货节|新春).*(?:坚果|干果)|(?:坚果|干果).*(?:年货|年货节|新春)", "New Year Nut Gift Promotion"),
    (r"(?=.*(?:年货|年货节|春节))(?=.*(?:零食|点心|蛋糕|蜜枣|阿胶))(?=.*直播)", "New Year Snack Live-stream"),
    (r"(?=.*(?:年货|年货节|春节))(?=.*(?:零食|点心|蛋糕|蜜枣|阿胶))(?=.*(?:礼盒|好礼))", "New Year Snack Gift Box"),
    (r"(?=.*(?:年货|年货节|春节))(?=.*蛋糕)", "New Year Dessert Promotion"),
    (r"(?=.*(?:年货|年货节|春节))(?=.*(?:阿胶|蜜枣))", "New Year Traditional Snack Promotion"),
    (r"(?:年货|年货节|春节).*(?:零食|点心)|(?:零食|点心).*(?:年货|年货节|春节)", "New Year Snack Promotion"),
    (r"(?:年货|年货节|春节).*(?:腊肠|腊肉)|(?:腊肠|腊肉).*(?:年货|年货节|春节)", "New Year Preserved Meat Promotion"),
    (r"(?:年货|年货节).*(?:生鲜)|(?:生鲜).*(?:年货|年货节)", "New Year Fresh Food Promotion"),
    (r"(?:年货|年货节).*(?:宠物食品|宠物用品)|(?:宠物食品|宠物用品).*(?:年货|年货节)", "New Year Pet Supplies Promotion"),
    (r"(?:年货|年货节).*(?:餐饮|美食|食品|酒水)|(?:餐饮|美食|食品|酒水).*(?:年货|年货节)", "New Year Food Promotion"),
    (r"(?:年货|年货节).*(?:美妆|护肤|美容)|(?:美妆|护肤|美容).*(?:年货|年货节)", "New Year Beauty Promotion"),
    (r"(?:年货|年货节).*(?:生活百货|家居百货)|(?:生活百货|家居百货).*(?:年货|年货节)", "New Year Household Goods Promotion"),
    (r"(?:年货|年货节).*(?:家电|电器)|(?:家电|电器).*(?:年货|年货节)", "New Year Appliance Promotion"),
    (r"(?:年货|年货节).*(?:教育|教培|培训|课程)|(?:教育|教培|培训|课程).*(?:年货|年货节)", "New Year Education Promotion"),
    (r"(?:年货|年货节).*(?:房地产|楼盘|房产)|(?:房地产|楼盘|房产).*(?:年货|年货节)", "New Year Real Estate Promotion"),
    (r"(?:年货|年货节|新春).*(?:袜子|鞋服|服装|西装|外套|羽绒服|跑鞋|运动鞋|长裤)|(?:袜子|鞋服|服装|西装|外套|羽绒服|跑鞋|运动鞋|长裤).*(?:年货|年货节|新春)", "New Year Fashion Promotion"),
    (r"(?:年货|年货节|新春).*(?:家居|家装|家具|床单)|(?:家居|家装|家具|床单).*(?:年货|年货节|新春)", "New Year Home Promotion"),
    (r"(?:年货|年货节|新春).*(?:珍珠|项链|珠宝|首饰)|(?:珍珠|项链|珠宝|首饰).*(?:年货|年货节|新春)", "New Year Jewelry Promotion"),
    (r"(?:年货|年货节).*(?:母婴|暖宝宝|剃须刀)|(?:母婴|暖宝宝|剃须刀).*(?:年货|年货节)", "New Year Personal Care Promotion"),
    (r"(?:年货|年货节).*直播预告|直播预告.*(?:年货|年货节)", "New Year Live-stream Preview"),
    (r"(?:年货|年货节).*直播.*倒计时|直播.*倒计时.*(?:年货|年货节)", "New Year Live-stream Countdown"),
    (r"(?:年货|年货节).*直播间背景|直播间背景.*(?:年货|年货节)", "New Year Live-stream Background"),
    (r"(?:年货|年货节).*直播间贴片|直播间贴片.*(?:年货|年货节)", "New Year Live-stream Overlay"),
    (r"(?:年货|年货节).*(?:直播)|(?:直播).*(?:年货|年货节)", "New Year Live-stream Promotion"),
    (r"(?:年货|年货节).*(?:线下门店)|(?:线下门店).*(?:年货|年货节)", "New Year Store Promotion"),
    (r"(?:年货|年货节).*(?:优惠券)|(?:优惠券).*(?:年货|年货节)", "New Year Coupon Promotion"),
    (r"小年专场|小年特卖", "Little New Year Sale"),
    (r"年末大清仓|年前大促|年底大促", "Year-end Clearance Sale"),
    (r"(?:年货|年货节).*预售|预售.*(?:年货|年货节)", "New Year Pre-sale Promotion"),
    (r"(?:年货|年货节).*红包|红包.*(?:年货|年货节)", "New Year Red Envelope Promotion"),
    (r"(?:年货|年货节).*满减|满减.*(?:年货|年货节)", "New Year Spend-and-save Promotion"),
    (r"年货节标签|年货.*文章标题", "New Year Shopping Article Graphic"),
    (r"按摩椅.*(?:年货|新春)|(?:年货|新春).*按摩椅", "New Year Massage Chair Promotion"),
    (r"年货节|年货", "New Year Shopping Promotion"),
    (r"开工倒计时", "Business Reopening Countdown"),
    (r"返工提醒|复工提醒", "Return-to-work Reminder"),
    (r"初八.*开工|开工.*初八", "Eighth Day Business Reopening"),
    (r"开门红", "Business Reopening Success Greeting"),
    (r"开工大吉|开门大吉|复工", "Business Reopening Greeting"),
    (r"以热血敬山河", "Army Day Patriotic Tribute"),
    (r"英魂千秋", "Army Day Heroes Tribute"),
    (r"星星?之?火.*燎原|星火燎原", "Army Day Revolutionary Heritage"),
    (r"东风浩荡|雷霆万钧", "Army Day Defense Strength Tribute"),
    (r"山河已?无恙", "Army Day Peace Tribute"),
    (r"(?:1927-2026|1927\s*[-–]\s*2026).*建军", "Army Day Anniversary Commemoration"),
    (r"长城守卫山河", "Army Day Great Wall Tribute"),
    (r"铭记光辉历程", "Army Day Historical Commemoration"),
    (r"建军节|八一建军", "Army Day Greeting"),
    (r"婚礼延期|延期婚礼|延期通知", "Wedding Postponement Notice"),
    (r"答谢宴|婚礼答谢", "Wedding Reception Invitation"),
    (r"save\s+the\s+date|wedding date announcement|婚期|婚礼日期|结婚日期", "Wedding Date Announcement"),
    (r"wedding banquet invitation|婚宴邀请|请宴", "Wedding Banquet Invitation"),
    (r"wedding day timeline", "Wedding Day Timeline Invitation"),
    (r"wedding celebration invitation|welcome to our celebration", "Wedding Celebration Invitation"),
    (r"wedding ceremony invitation", "Wedding Ceremony Invitation"),
    (r"婚礼邀请函|结婚邀请函|婚礼请柬|结婚请柬|婚宴邀请", "Wedding Invitation"),
    (r"(?=.*春节)(?=.*(?:美业|美容|美发))", "Chinese New Year Beauty Promotion"),
    (r"(?=.*母亲节)(?=.*(?:美业|美容|美妆|护肤))", "Mother's Day Beauty Promotion"),
    (r"(?=.*妇女节)(?=.*(?:美业|美容|美妆|护肤))", "Women's Day Beauty Promotion"),
    (r"(?=.*七夕)(?=.*(?:美业|美容|美妆|护肤))", "Qixi Beauty Promotion"),
    (r"(?=.*520)(?=.*(?:美业|美容|美妆|护肤))", "May 20 Beauty Promotion"),
    (r"(?=.*情人节)(?=.*(?:美业|美容|美妆|护肤))", "Valentine's Day Beauty Promotion"),
    (r"(?=.*国庆)(?=.*(?:美业|美容|美发|美妆|护肤))", "National Day Beauty Promotion"),
    (r"(?=.*元旦)(?=.*(?:美业|美容|美发|美妆|护肤))", "New Year's Day Beauty Promotion"),
    (r"(?=.*元宵)(?=.*(?:美业|美容|美发|美妆|护肤))", "Lantern Festival Beauty Promotion"),
    (r"(?=.*双十一)(?=.*(?:美妆|护肤|美业))", "Double 11 Beauty Promotion"),
    (r"(?=.*双十二)(?=.*(?:美妆|护肤|美业))", "Double 12 Beauty Promotion"),
    (r"(?=.*(?:黑色星期五|黑五))(?=.*(?:美妆|护肤|美业))", "Black Friday Beauty Promotion"),
    (r"(?=.*618)(?=.*(?:美妆|护肤|美业))", "618 Beauty Promotion"),
    (r"美肤卡|美容卡|美业会员卡|美容会员卡|美容储值卡", "Beauty Membership Card"),
    (r"(?:跨境|跨境电商).*(?:美容|美妆|护肤)|(?:美容|美妆|护肤).*(?:跨境|跨境电商)", "Cross-border Beauty Products"),
    (r"美容馆活动|美容院活动", "Beauty Salon Campaign"),
    (r"美睫.*纹眉|纹眉.*美睫", "Eyebrow & Eyelash Services"),
    (r"皮肤管理", "Skin Management Promotion"),
    (r"美业.*开业|美容.*开业", "Beauty Salon Grand Opening"),
    (r"开春特惠.*(?:美业|美容)|(?:美业|美容).*开春特惠", "Spring Beauty Promotion"),
    (r"夏季美业|夏日美业", "Summer Beauty Promotion"),
    (r"美业福利|美容福利", "Beauty Salon Special Offer"),
    (r"美业会员充值|美容.*充值", "Beauty Membership Recharge"),
    (r"美容.*积分兑换|美业.*积分兑换", "Beauty Rewards Redemption"),
    (r"美容.*周年|美业.*周年", "Beauty Salon Anniversary"),
    (r"美容.*套餐|美业.*套餐|护理套餐", "Beauty Treatment Package"),
    (r"美业.*会员权益|美容.*会员权益", "Beauty Membership Benefits"),
    (r"美业营销", "Beauty Industry Promotion"),
    (r"美容营销", "Beauty Salon Promotion"),
    (r"超声炮", "Ultrasound Aesthetic Treatment"),
    (r"(?:美业|美容).*(?:折扣|优惠|特惠)", "Beauty Service Promotion"),
    (r"活动扳手|扳手", "Hand Tool Promotion"),
    (r"数控机床|机床", "Machine Tool Promotion"),
    (r"激光切割机", "Laser Cutting Machine Promotion"),
    (r"包装机|封口机", "Packaging Machine Promotion"),
    (r"印刷机|打印设备", "Printing Equipment Promotion"),
    (r"泵|水泵", "Industrial Pump Promotion"),
    (r"空压机|压缩机", "Air Compressor Promotion"),
    (r"液压机|液压设备", "Hydraulic Equipment Promotion"),
    (r"工业机器人|机器人手臂|机械臂", "Industrial Robot Promotion"),
    (r"毛巾|浴巾", "Towel Promotion"),
    (r"四件套|床上三件套|床上用品|床品|被子", "Bedding Promotion"),
    (r"床帘", "Bed Curtain Promotion"),
    (r"收纳家具", "Storage Furniture Promotion"),
    (r"落地衣架|衣帽架", "Clothes Rack Promotion"),
    (r"椅子", "Chair Promotion"),
    (r"书桌|写字台", "Desk Promotion"),
    (r"扫地机器人", "Robot Vacuum Promotion"),
    (r"料理机|破壁机", "Food Processor Promotion"),
    (r"洗碗机", "Dishwasher Promotion"),
    (r"挂烫机|蒸汽熨斗", "Garment Steamer Promotion"),
    (r"烧水壶|电热水壶", "Electric Kettle Promotion"),
    (r"电脑主机|台式电脑|一体机", "Desktop Computer Promotion"),
    (r"笔记本电脑|笔记本", "Laptop Computer Promotion"),
    (r"智能手机|手机产品", "Smartphone Promotion"),
    (r"耳机|蓝牙耳机", "Headphones Promotion"),
    (r"数码相机|微单|单反", "Digital Camera Promotion"),
    (r"投影仪", "Projector Promotion"),
    (r"音响|音箱", "Speaker Promotion"),
    (r"机械键盘|电脑键盘", "Computer Keyboard Promotion"),
    (r"鼠标", "Computer Mouse Promotion"),
    (r"充电宝|移动电源", "Power Bank Promotion"),
    (r"充电器|数据线", "Charger & Cable Promotion"),
    (r"电视机|电视\b", "Television Promotion"),
    (r"冰箱", "Refrigerator Promotion"),
    (r"洗衣机", "Washing Machine Promotion"),
    (r"空调", "Air Conditioner Promotion"),
    (r"电饭煲|电饭锅", "Rice Cooker Promotion"),
    (r"吸尘器", "Vacuum Cleaner Promotion"),
    (r"咖啡机", "Coffee Machine Promotion"),
    (r"小型家电|小家电", "Small Appliance Promotion"),
    (r"年中大促|年中促销|年中钜惠|年中盛典", "Mid-year Sale"),
    (r"年终大促|年终促销|年末大促", "Year-end Sale"),
    (r"免费停车|停车优惠", "Free Parking Promotion"),
    (r"周年充值|充值活动|充值优惠", "Recharge Promotion"),
    (r"福袋", "Lucky Bag Promotion"),
    (r"买家秀", "Customer Photo Campaign"),
    (r"每日一题", "Daily Quiz"),
    (r"研学", "Educational Tour Promotion"),
    (r"奶粉", "Infant Formula Promotion"),
    (r"家政|保洁服务", "Home Cleaning Service"),
    (r"物流|快递", "Delivery Service Promotion"),
    (r"短视频剪辑", "Video Editing Service"),
    (r"live\s*house|livehouse", "Live Music Venue Promotion"),
    (r"主图套装|商品套装|产品套装", "Product Bundle Showcase"),
    (r"细节标注|展示细节|产品细节|功能标注", "Product Feature Showcase"),
    (r"多场景|场景展示|使用场景|无文字遮挡", "Lifestyle Product Showcase"),
    (r"产品图标|主图图标|商品图标|product icon", "Product Feature Highlight"),
    (r"跨境电商", "Cross-border Product Promotion"),
    (r"跨店满减|满\s*\d+\s*减|满减", "Spend-and-save Promotion"),
    (r"爆款直降|直降", "Direct Discount Promotion"),
    (r"全场低至|低至\s*\d+\s*折", "Storewide Discount Promotion"),
    (r"内购", "Employee Purchase Promotion"),
    (r"商超|超市", "Supermarket Promotion"),
    (r"礼物|好礼|送礼", "Gift Promotion"),
    (r"酒吧|夜店|夜场", "Bar & Nightlife Promotion"),
    (r"水上乐园|水世界", "Water Park Promotion"),
    (r"游乐园|游乐场", "Amusement Park Promotion"),
    (r"桌游", "Board Game Promotion"),
    (r"轰趴|派对馆", "Party Venue Promotion"),
    (r"台球|桌球", "Billiards Club Promotion"),
    (r"电竞|王者荣耀|lpl", "Esports Promotion"),
    (r"电影|电视剧|影视", "Film & Television Promotion"),
    (r"玩具店|创意玩具", "Toy Store Promotion"),
    (r"手作|手工|画画", "Arts & Crafts Promotion"),
    (r"婚纱", "Wedding Dress Promotion"),
    (r"快闪", "Pop-up Event Promotion"),
    (r"等位福利|排队福利", "Waiting Customer Offer"),
    (r"宠粉群|进群福利|社群福利", "Customer Community Offer"),
    (r"关节贴|贴敷", "Joint Patch Promotion"),
    (r"房地产|楼盘|房产", "Real Estate Promotion"),
    (r"广告传媒|广告公司|传媒营销", "Advertising Service Promotion"),
    (r"数码配件", "Digital Accessory Promotion"),
    (r"数码家电|家用电器|电器营销", "Electronics & Appliance Promotion"),
    (r"食品春节|春节食品|食品类", "Food Product Promotion"),
    (r"干果", "Dried Fruit Promotion"),
    (r"线下门店", "In-store Promotion"),
    (r"补差价", "Price Difference Payment"),
    (r"下单流程|购买流程", "Ordering Guide"),
    (r"售后服务|售后须知|售后保障", "After-sales Service"),
    (r"客服|答疑解惑", "Customer Support"),
    (r"加湿器", "Humidifier Promotion"),
    (r"直播(?:间)?(?:上下)?贴片|直播贴片", "Live-stream Overlay"),
    (r"直播间背景|直播背景", "Live-stream Background"),
    (r"直播预告|开播预告", "Live-stream Preview"),
    (r"直播(?:福利|宠粉)|宠粉直播", "Live-stream Giveaway"),
    (r"直播(?:战报|喜报)|直播.*(?:销量|业绩)", "Live-stream Sales Results"),
    (r"优惠券|领券|折扣券", "Coupon Promotion"),
    (r"代金券|抵用券", "Cash Voucher Promotion"),
    (r"礼品券|礼物券", "Gift Voucher Promotion"),
    (r"优惠卡|折扣卡", "Discount Card Promotion"),
    (r"价格标签|促销标签", "Sale Price Tag"),
    (r"好评返现|返现卡|售后卡", "Customer Review Reward"),
    (r"抽奖|开奖|幸运奖", "Prize Draw Promotion"),
    (r"团购|拼团", "Group Buying Promotion"),
    (r"会员日|会员专享|会员福利", "Member Day Promotion"),
    (r"清仓|清货", "Clearance Promotion"),
    (r"秒杀|限时抢购", "Flash Sale Promotion"),
    (r"预售|预约抢购", "Pre-sale Promotion"),
    (r"周年庆|周年店庆|店庆", "Anniversary Sale"),
    (r"新店开业|盛大开业|开业大酬宾", "Grand Opening Promotion"),
    (r"试营业", "Trial Opening Promotion"),
    (r"新品|上新|首发", "New Product Launch"),
    (r"商品详情页|产品详情页|详情页", "Product Detail Promotion"),
    (r"商品列表|产品列表", "Product Catalog Promotion"),

    # Food, beverages, dining occasions, and grocery products.
    (r"儿童餐|宝宝餐|亲子餐|小朋友套餐", "Kids' Meal Promotion"),
    (r"年夜饭|团圆饭|尾牙宴", "Reunion Dinner Promotion"),
    (r"下午茶", "Afternoon Tea Promotion"),
    (r"早餐|早午餐|brunch", "Breakfast Promotion"),
    (r"汉堡|汉堡包", "Burger Promotion"),
    (r"炸鸡|鸡排", "Fried Chicken Promotion"),
    (r"披萨|比萨", "Pizza Promotion"),
    (r"火锅", "Hot Pot Promotion"),
    (r"烧烤|烤肉", "Barbecue Promotion"),
    (r"小龙虾|龙虾", "Crayfish Promotion"),
    (r"海鲜", "Seafood Promotion"),
    (r"酸辣粉", "Hot-and-sour Noodle Promotion"),
    (r"螺蛳粉", "Luosifen Promotion"),
    (r"米线|米粉", "Rice Noodle Promotion"),
    (r"面馆|面条|拉面", "Noodle Promotion"),
    (r"私房菜", "Private Kitchen Promotion"),
    (r"中餐|中式餐饮", "Chinese Cuisine Promotion"),
    (r"西餐|西式餐饮", "Western Cuisine Promotion"),
    (r"日料|日本料理|寿司", "Japanese Cuisine Promotion"),
    (r"烘焙|面包|贝果", "Bakery Promotion"),
    (r"蛋糕|甜品|甜点", "Dessert Promotion"),
    (r"咖啡", "Coffee Promotion"),
    (r"奶茶|茶饮", "Tea Beverage Promotion"),
    (r"茶叶|茗茶", "Tea Promotion"),
    (r"果汁|饮料|饮品", "Beverage Promotion"),
    (r"啤酒|白酒|红酒|酒水", "Alcoholic Beverage Promotion"),
    (r"零食|休闲食品", "Snack Promotion"),
    (r"坚果", "Nut Snack Promotion"),
    (r"水果|奇异果|橙子|苹果|西瓜|草莓|芒果", "Fruit Promotion"),
    (r"蔬菜|菜市场", "Vegetable Promotion"),
    (r"生鲜|食品生鲜", "Fresh Grocery Promotion"),
    (r"菜单|菜谱|酒单", "Menu Promotion"),
    (r"食谱|做法|烹饪", "Recipe Guide"),
    (r"探店|餐厅测评|美食测评", "Restaurant Review"),
    (r"餐饮团购|美食团购", "Restaurant Group Buying"),

    # Beauty, personal care, and local beauty services.
    (r"(?:美业|美容|美甲|美睫|美发).*(?:价目表|价格表)|(?:价目表|价格表).*(?:美业|美容|美甲|美睫|美发)", "Beauty Service Price List"),
    (r"(?:美业|美容|美甲|美睫|美发).*(?:个人介绍|个人简介|名片)|(?:个人介绍|个人简介|名片).*(?:美业|美容|美甲|美睫|美发)", "Beauty Professional Profile"),
    (r"(?:美业|美容).*(?:预约|到店)|(?:预约|到店).*(?:美业|美容)", "Beauty Service Appointment"),
    (r"美业营业|美容营业", "Beauty Business Hours"),
    (r"精华液|精华露|美妆精华", "Skincare Serum Promotion"),
    (r"遮瑕|遮瑕膏", "Concealer Promotion"),
    (r"面霜|乳霜", "Face Cream Promotion"),
    (r"洁面|洗面奶|面部清洁", "Facial Cleanser Promotion"),
    (r"爽肤水|化妆水|护肤水", "Facial Toner Promotion"),
    (r"乳液|身体乳", "Skin Lotion Promotion"),
    (r"沐浴液|沐浴露", "Body Wash Promotion"),
    (r"面膜", "Facial Mask Promotion"),
    (r"防晒", "Sunscreen Promotion"),
    (r"眼霜", "Eye Cream Promotion"),
    (r"口红|唇膏", "Lipstick Promotion"),
    (r"粉底|气垫|底妆", "Complexion Makeup Promotion"),
    (r"定妆喷雾", "Setting Spray Promotion"),
    (r"化妆包", "Cosmetic Bag Promotion"),
    (r"眼影|眼妆|睫毛膏", "Eye Makeup Promotion"),
    (r"香水|香氛", "Perfume Promotion"),
    (r"洗发水|洗发产品|护发", "Haircare Promotion"),
    (r"补水|保湿|水乳", "Hydrating Skincare Promotion"),
    (r"美容仪", "Beauty Device Promotion"),
    (r"热玛吉", "Thermage Treatment Promotion"),
    (r"头疗", "Scalp Treatment Promotion"),
    (r"纹眉|眉毛|眉形|半永久", "Eyebrow Beauty Service"),
    (r"祛痘|痘肌|痘痘", "Acne Care Promotion"),
    (r"祛斑|淡斑|色斑", "Dark Spot Care Promotion"),
    (r"抗衰|抗老|紧致|除皱", "Anti-aging Skincare Promotion"),
    (r"美白|提亮|亮肤", "Skin Brightening Promotion"),
    (r"敏感肌|舒缓|修护", "Sensitive Skin Care Promotion"),
    (r"控油|油皮", "Oil-control Skincare Promotion"),
    (r"面部护理|面部管理|脸部护理", "Facial Care Service"),
    (r"身体护理|身体管理|美体|塑形", "Body Care Service"),
    (r"纹绣|美瞳线", "Permanent Makeup Service"),
    (r"化妆培训|美容培训|美容精英班", "Beauty Training Program"),
    (r"淘宝首页装修|店铺首页装修", "Beauty Storefront Design"),
    (r"夏日美妆|夏季美妆", "Summer Beauty Promotion"),
    (r"换季护肤|秋季护肤", "Seasonal Skincare Promotion"),
    (r"护肤套装|护肤套组|全套", "Skincare Set Promotion"),
    (r"美妆护肤|护肤品|美容护肤", "Beauty & Skincare Promotion"),
    (r"美甲|甲片", "Nail Service Promotion"),
    (r"美睫|种睫毛", "Eyelash Service Promotion"),
    (r"美容院|美容美体|美容美业", "Beauty Salon Promotion"),
    (r"皮肤管理|医美|轻医美", "Aesthetic Treatment Promotion"),
    (r"美发|理发|烫发|染发", "Hair Salon Promotion"),
    (r"脱毛", "Hair Removal Promotion"),
    (r"植发|防脱发|脱发", "Hair Loss Care Promotion"),
    (r"spa|按摩|推拿|足疗", "Spa & Massage Promotion"),
    (r"化妆师|跟妆|彩妆服务", "Makeup Service Promotion"),
    (r"美业价目表|美容价目表|美容价格表", "Beauty Service Price List"),

    # Fashion products and styling topics.
    (r"春季通勤|早春通勤", "Spring Commute Outfits"),
    (r"一周通勤|通勤周|职场通勤|通勤穿搭", "Workwear Outfits"),
    (r"中性穿搭", "Gender-neutral Outfits"),
    (r"健身穿搭|运动穿搭", "Gym Outfits"),
    (r"夏季牛仔|夏日牛仔", "Summer Denim Outfits"),
    (r"平价穿搭", "Affordable Outfits"),
    (r"一周\s*ootd|女大一周", "Weekly OOTD"),
    (r"演唱会穿搭", "Concert Outfits"),
    (r"冬季\s*ootd|冬季穿搭|秋冬穿搭", "Winter Outfits"),
    (r"韩系甜美|韩系穿搭", "Korean-style Outfits"),
    (r"秋季穿搭|秋季质感穿搭", "Autumn Outfits"),
    (r"春季时尚|早春活力|早春穿搭", "Spring Outfits"),
    (r"换季穿搭", "Transitional Season Outfits"),
    (r"出行穿搭|出街穿搭|潮流出街", "Going-out Outfits"),
    (r"休闲风穿搭", "Casual Outfits"),
    (r"松弛感穿搭", "Relaxed Outfits"),
    (r"文艺穿搭", "Artsy Outfits"),
    (r"高智感穿搭", "Intellectual-style Outfits"),
    (r"少女感穿搭|元气少女穿搭|俏皮可爱感穿搭", "Youthful Outfits"),
    (r"丝绸.*吊带|吊带.*丝绸", "Silk Camisole Guide"),
    (r"运动内衣|运动文胸", "Sports Bra Guide"),
    (r"婴儿服饰|婴儿衣服", "Baby Clothing Guide"),
    (r"学生袜|长筒.*袜|冬天.*袜", "Seasonal Hosiery Guide"),
    (r"无痕.*(?:内衣|文胸)|空气文胸|氧气文胸", "Seamless Bra Guide"),
    (r"蕾丝.*内衣|内衣.*蕾丝", "Lace Lingerie Guide"),
    (r"塑形|塑造身型", "Shapewear Guide"),
    (r"睡眠可穿", "Sleep Bra Guide"),
    (r"内衣|内裤|文胸", "Underwear Promotion"),
    (r"袜子|裤袜", "Hosiery Promotion"),
    (r"童装", "Children's Clothing Promotion"),
    (r"女装|女士穿搭|女生穿搭", "Women's Fashion Promotion"),
    (r"男装|男士穿搭|男生穿搭", "Men's Fashion Promotion"),
    (r"连衣裙|裙装|裙子", "Dress Promotion"),
    (r"牛仔裤", "Jeans Promotion"),
    (r"短裤", "Shorts Promotion"),
    (r"衬衫", "Shirt Promotion"),
    (r"西装|西服", "Suit Promotion"),
    (r"t恤|短袖|上衣", "Top & T-shirt Promotion"),
    (r"卫衣|毛衣|针织衫", "Sweater & Knitwear Promotion"),
    (r"外套|夹克|风衣", "Jacket & Coat Promotion"),
    (r"长裤|休闲裤|阔腿裤", "Pants Promotion"),
    (r"冲锋衣", "Outdoor Jacket Promotion"),
    (r"羽绒服|棉服", "Winter Coat Promotion"),
    (r"舞蹈鞋", "Dance Shoe Promotion"),
    (r"帆布鞋", "Canvas Shoe Promotion"),
    (r"运动鞋|跑鞋", "Athletic Shoe Promotion"),
    (r"高跟鞋", "High Heel Promotion"),
    (r"鞋履|鞋子|女鞋|男鞋", "Footwear Promotion"),
    (r"双肩包|书包", "Backpack Promotion"),
    (r"旅行包|行李箱|拉杆箱", "Travel Bag Promotion"),
    (r"包包|手提包|女包", "Bag Promotion"),
    (r"鞋服箱包|服饰类|服装类", "Fashion & Accessories Promotion"),
    (r"珠宝|首饰|项链|戒指|耳环", "Jewelry Promotion"),
    (r"眼镜|墨镜", "Eyewear Promotion"),
    (r"汉服", "Traditional Dress Promotion"),
    (r"春季穿搭|开春穿搭", "Spring Outfit Guide"),
    (r"夏季穿搭|夏日穿搭", "Summer Outfit Guide"),
    (r"秋季穿搭", "Autumn Outfit Guide"),
    (r"冬季穿搭|秋冬穿搭", "Winter Outfit Guide"),
    (r"ootd|穿搭指南|穿搭分享", "Outfit Guide"),

    # Home, appliances, household goods, and industrial products.
    (r"四件套|床品|寝具|家纺", "Bedding Promotion"),
    (r"厨房收纳|收纳吊篮|收纳用品", "Kitchen Storage Promotion"),
    (r"厨房用具|厨房用品|厨具|锅具", "Kitchenware Promotion"),
    (r"洗涤用具|清洁用品|洗衣液", "Household Cleaning Promotion"),
    (r"水杯|保温杯|杯子", "Drinkware Promotion"),
    (r"香薰|香氛蜡烛", "Home Fragrance Promotion"),
    (r"沙发", "Sofa Promotion"),
    (r"床垫", "Mattress Promotion"),
    (r"灯具|台灯|照明", "Lighting Promotion"),
    (r"卫浴|浴室", "Bathroom Product Promotion"),
    (r"家具|家居建材|家装", "Home Furnishing Promotion"),
    (r"汽车|车展|车险", "Automotive Promotion"),
    (r"机械设备|工业器械|工业设备", "Industrial Equipment Promotion"),
    (r"五金|工具", "Hardware Tool Promotion"),

    # Recruitment roles, industries, and employment stages.
    (r"月榜销冠|月度冠军|月度销冠", "Monthly Sales Champion"),
    (r"季度营业额|季度业绩", "Quarterly Sales Achievement"),
    (r"团队获奖|团队表彰|团队销量", "Team Achievement"),
    (r"员工喜报|员工表彰|个人表彰", "Employee Recognition"),
    (r"销售冠军|销售喜报|销售业绩|销量喜报|销冠", "Sales Achievement"),
    (r"银行存款.*喜报|存款喜报", "Bank Deposit Achievement"),
    (r"医疗保健.*喜报|医疗.*喜报", "Healthcare Achievement"),
    (r"学校.*评比|全国评比|学生.*获奖", "Academic Achievement"),
    (r"绩效红榜|业绩冲刺", "Performance Ranking"),
    (r"数据喜报|大事记", "Business Milestone"),
    (r"入职背调|背景调查", "Employment Background Checks"),
    (r"考编|事业编", "Public Institution Exam Preparation"),
    (r"港硕|香港硕士|香港留学", "Hong Kong Master's Application"),
    (r"回南天", "Seasonal Humidity"),
    (r"行业趋势|行业分析", "Industry Trends"),
    (r"财经人士|财经经验", "Financial Career Insights"),
    (r"暗恋", "Unrequited Love"),
    (r"就业指导|就业建议", "Employment Guidance"),
    (r"血型与性格|血型.*性格", "Blood Type & Personality"),
    (r"幼儿自理|自理能力", "Child Independence Skills"),
    (r"白羊座|金牛座|双子座|巨蟹座|狮子座|处女座|天秤座|天蝎座|射手座|摩羯座|水瓶座|双鱼座", "Zodiac Personality"),
    (r"和上司聊天|上司沟通|领导沟通", "Manager Communication"),
    (r"身体求救信号|身体信号", "Health Warning Signs"),
    (r"变白|美白习惯", "Skin Brightening Tips"),
    (r"饥饿营销", "Scarcity Marketing"),
    (r"人际交往|人际关系", "Interpersonal Skills"),
    (r"平面设计软件|设计软件", "Graphic Design Software"),
    (r"普通人的选择|人生选择", "Life Choices"),
    (r"变现逻辑|内容变现|自媒体变现", "Content Monetization"),
    (r"春天做的|春日清单", "Spring Activity Ideas"),
    (r"职场晋升|升职|职场成长", "Career Advancement"),
    (r"人生意义|人生方向|寻找.*意义", "Life Purpose"),
    (r"自我认知|了解自己", "Self-awareness"),
    (r"自律|习惯养成", "Habit Building"),
    (r"拖延", "Overcoming Procrastination"),
    (r"情商", "Emotional Intelligence"),
    (r"独处", "Healthy Solitude"),
    (r"断舍离|整理收纳", "Decluttering & Organization"),
    (r"时间管理", "Time Management"),
    (r"复盘", "Personal Review"),
    (r"面试技巧|面试经验", "Interview Skills"),
    (r"简历技巧|简历优化", "Resume Writing"),
    (r"薪资|工资|谈薪", "Salary Negotiation"),
    (r"副业", "Side Hustle Guide"),
    (r"创业", "Entrepreneurship Guide"),
    (r"房产中介|靠谱中介", "Real Estate Agent Guide"),
    (r"搬家", "Moving Guide"),
    (r"维生素", "Vitamin Guide"),
    (r"免疫力", "Immune Health"),
    (r"心脏", "Heart Health"),
    (r"蛀牙|牙齿|口腔", "Dental Health"),
    (r"运动损伤", "Sports Injury Prevention"),
    (r"设计师|设计岗位", "Designer Recruitment"),
    (r"程序员|开发工程师|技术岗位|互联网招聘", "Technology Recruitment"),
    (r"销售招聘|销售岗位|业务员", "Sales Recruitment"),
    (r"教师招聘|老师招聘|教育招聘", "Teacher Recruitment"),
    (r"餐饮招聘|服务员|厨师招聘", "Restaurant Staff Recruitment"),
    (r"美业招聘|美容师|美发师", "Beauty Staff Recruitment"),
    (r"主播招聘|直播招聘", "Live-stream Host Recruitment"),
    (r"骑手招聘|配送员|快递员", "Delivery Staff Recruitment"),
    (r"兼职|小时工", "Part-time Job Recruitment"),
    (r"实习生|实习招聘", "Internship Recruitment"),
    (r"春招|春季招聘", "Spring Recruitment"),
    (r"秋招|秋季招聘", "Autumn Recruitment"),
    (r"校园招聘|校招", "Campus Recruitment"),
    (r"社会招聘|社招", "Experienced Hire Recruitment"),

    # Notices and announcements by concrete event or operational issue.
    (r"春节.*(?:返乡|安全|注意事项)", "Chinese New Year Travel Safety Notice"),
    (r"春节.*值班|新春值班", "Chinese New Year Duty Roster"),
    (r"(?:物业|小区|房地产).*春节.*放假", "Property Chinese New Year Schedule"),
    (r"(?:企业|公司|行政办公).*春节.*放假", "Company Chinese New Year Schedule"),
    (r"(?:门店|店铺|商家).*春节.*放假", "Store Chinese New Year Schedule"),
    (r"店休|暂停营业|休息一天", "Temporary Closure Notice"),
    (r"营业时间|营业通知", "Business Hours Notice"),
    (r"放假通知|假期通知|放假通告", "Holiday Schedule Notice"),
    (r"停水", "Water Outage Notice"),
    (r"停电", "Power Outage Notice"),
    (r"停课", "Class Suspension Notice"),
    (r"延期|延迟|推迟", "Postponement Notice"),
    (r"涨价|调价|价格调整", "Price Change Notice"),
    (r"搬迁|迁址", "Relocation Notice"),
    (r"会议通知|开会通知", "Meeting Notice"),
    (r"比赛通知|竞赛通知", "Competition Notice"),
    (r"考试通知|考试安排", "Exam Notice"),
    (r"物业通知|小区通知|社区通知", "Property Management Notice"),
    (r"失物招领|寻物启事", "Lost-and-found Notice"),
    (r"寻人启事", "Missing Person Notice"),
    (r"天气预警|暴雨|台风|高温预警", "Weather Alert"),
    (r"防诈骗|反诈", "Fraud Prevention Notice"),
    (r"消防|防火", "Fire Safety Notice"),
    (r"核酸|疫情|防疫", "Public Health Notice"),

    # Education, exams, careers, health, and Xiaohongshu knowledge topics.
    (r"上课认真|认真听讲", "Classroom Study Skills"),
    (r"期末周|期末考试", "Final Exam Preparation"),
    (r"35岁.*人生|人生建议", "Life Advice"),
    (r"国考|省考|公务员笔试", "Civil Service Exam Preparation"),
    (r"朋友圈美学", "Social Media Aesthetics"),
    (r"高敏感人群|高敏感者", "Highly Sensitive Person Careers"),
    (r"久坐.*腰|养腰|腰部", "Lower Back Health"),
    (r"育婴师|月嫂", "Childcare Career Comparison"),
    (r"商业思维", "Business Thinking"),
    (r"货币性基金|货币基金", "Money Market Funds"),
    (r"甲醛", "Formaldehyde Safety"),
    (r"自媒体.*浏览量|提高浏览量", "Content Audience Growth"),
    (r"品牌营销.*调研|营销前期调研", "Brand Market Research"),
    (r"一点就炸|容易发怒|情绪爆发", "Anger Management"),
    (r"靠谱工作|适合的工作", "Job Selection"),
    (r"进入工作状态|工作状态", "Work Focus"),
    (r"提分|提高成绩", "Academic Improvement"),
    (r"适合自己的职业|职业方向", "Career Direction"),
    (r"涨粉|增加粉丝", "Social Media Audience Growth"),
    (r"就业补贴", "Employment Subsidy Guide"),
    (r"今日宜努力|坚持励志|坚持.*努力", "Persistence Motivation"),
    (r"勇敢前行|勇敢向前", "Courage Motivation"),
    (r"好心情", "Positive Mood Greeting"),
    (r"月初问候|月初", "Monthly Greeting"),
    (r"控糖|血糖|糖尿病", "Blood Sugar Management"),
    (r"熬夜|睡眠|失眠", "Sleep Health"),
    (r"缓解压力|压力管理|减压", "Stress Management"),
    (r"焦虑|内耗|情绪稳定", "Emotional Wellbeing"),
    (r"社交恐惧|社恐", "Social Anxiety"),
    (r"口才|沟通技巧|表达能力", "Communication Skills"),
    (r"提升格局|认知提升", "Personal Development Reading"),
    (r"读书|书单|书籍|好书", "Book Recommendations"),
    (r"做笔记|笔记方法|错题", "Note-taking & Study Skills"),
    (r"行测|公务员考试|考公", "Civil Service Exam Preparation"),
    (r"考研|研究生考试", "Postgraduate Exam Preparation"),
    (r"高考志愿|志愿填报", "College Application Guide"),
    (r"高考倒计时", "College Entrance Exam Countdown"),
    (r"高考加油|高考祝福", "College Entrance Exam Encouragement"),
    (r"四六级|英语四级|英语六级", "College English Test Preparation"),
    (r"雅思|托福", "English Proficiency Test Preparation"),
    (r"英语学习|学英语", "English Learning"),
    (r"韩语", "Korean Learning"),
    (r"日语", "Japanese Learning"),
    (r"小学|小学生", "Primary School Learning"),
    (r"初中|中学生", "Middle School Learning"),
    (r"大学生活|大学生", "University Life"),
    (r"选专业|专业选择", "Academic Major Selection"),
    (r"求职|找工作|面试|简历", "Job Search Guide"),
    (r"体制内|公务员工作", "Public-sector Careers"),
    (r"职场沟通|职场关系|职场生存", "Workplace Skills"),
    (r"租房|房东|房源|中介", "Rental Housing Guide"),
    (r"理财|省钱|存钱", "Personal Finance Guide"),
    (r"护眼|眼睛疲劳", "Eye Care"),
    (r"颈椎|肩颈", "Neck & Shoulder Health"),
    (r"减脂|减肥|瘦身", "Weight Management"),
    (r"健身|力量训练", "Fitness Training"),
    (r"瑜伽", "Yoga Practice"),
    (r"饮食|营养|健康吃", "Healthy Eating"),
    (r"秋燥", "Autumn Dryness Care"),
    (r"三伏天|三伏", "Dog Days Wellness"),
    (r"中医|穴位|艾灸", "Traditional Chinese Medicine"),
    (r"恋爱|情侣|异地恋", "Relationship Advice"),
    (r"相亲|征婚|征友|脱单", "Dating & Matchmaking"),
    (r"育儿|带娃|亲子教育", "Parenting Guide"),
    (r"婴儿|宝宝护理|母婴", "Baby Care"),
    (r"猫咪|养猫", "Cat Care"),
    (r"狗狗|养狗", "Dog Care"),
    (r"旅行攻略|旅游攻略", "Travel Guide"),
    (r"露营", "Camping Guide"),
    (r"拍照技巧|摄影技巧|修图", "Photography Guide"),
    (r"自我激励|励志语录|励志金句", "Self-motivation Quotes"),
    (r"正能量|富有能量", "Positive Energy Quotes"),
    (r"保持乐观|乐观语录", "Optimism Quotes"),
    (r"作家经典语录|作家语录", "Author Quotes"),
    (r"阅读语录|读书语录", "Reading Quotes"),
    (r"青年金句|青春语录", "Youth Inspiration Quotes"),
    (r"诗.*春|春.*诗", "Spring Poetry"),
    (r"生命力语句|生命力", "Vitality Quotes"),
    (r"人生体验|人生感悟", "Life Reflection Quotes"),
    (r"祝愿前程|前程似锦", "Future Wishes"),
    (r"早春温柔|温柔文案", "Gentle Seasonal Copy"),
    (r"清醒语录|人间清醒", "Self-awareness Quotes"),
    (r"哲理金句|哲理语录", "Philosophical Quotes"),
    (r"暗恋.*文案|文案.*暗恋", "Unrequited Love Quotes"),
    (r"文艺语录|文艺文案", "Literary Quotes"),
    (r"文案|金句|句子|摘抄|语录", "Writing & Quotations"),

    # Holiday subdivisions and zodiac-year greetings.
    (r"圣诞节?.*(?:餐饮|美食|餐厅)|(?:餐饮|美食|餐厅).*圣诞节?", "Christmas Dining Promotion"),
    (r"圣诞节?.*(?:教育|教培|体验课)|(?:教育|教培|体验课).*圣诞节?", "Christmas Education Promotion"),
    (r"圣诞节?.*(?:鞋服|服装)|(?:鞋服|服装).*圣诞节?", "Christmas Fashion Promotion"),
    (r"圣诞节?.*(?:生活百货|家居百货)|(?:生活百货|家居百货).*圣诞节?", "Christmas Household Goods Promotion"),
    (r"圣诞(?:节)?.*礼物|礼物.*圣诞(?:节)?", "Christmas Gift Promotion"),
    (r"圣诞节?.*门店|门店.*圣诞节?", "Christmas Store Promotion"),
    (r"妇女节.*(?:美妆|护肤)|(?:美妆|护肤).*妇女节", "Women's Day Beauty Promotion"),
    (r"520.*(?:美妆|护肤)|(?:美妆|护肤).*520", "May 20 Beauty Promotion"),
    (r"母亲节.*(?:美妆|护肤)|(?:美妆|护肤).*母亲节", "Mother's Day Beauty Promotion"),
    (r"七夕.*(?:美妆|护肤)|(?:美妆|护肤).*七夕", "Qixi Beauty Promotion"),
    (r"情人节.*(?:美妆|护肤)|(?:美妆|护肤).*情人节", "Valentine's Day Beauty Promotion"),
    (r"中秋.*月饼|月饼.*中秋", "Mid-Autumn Mooncake Gift"),
    (r"中秋.*大闸蟹|大闸蟹.*中秋", "Mid-Autumn Hairy Crab Promotion"),
    (r"(?=.*中秋)(?=.*(?:餐饮|美食|家宴|团圆宴))", "Mid-Autumn Dining Promotion"),
    (r"(?=.*中秋)(?=.*(?:鞋服|服装))", "Mid-Autumn Fashion Promotion"),
    (r"(?=.*中秋)(?=.*(?:生活百货|家居百货))", "Mid-Autumn Household Goods Promotion"),
    (r"元旦.*(?:美妆|护肤)|(?:美妆|护肤).*元旦", "New Year's Day Beauty Promotion"),
    (r"国庆节?.*(?:美妆|护肤)|(?:美妆|护肤).*国庆节?", "National Day Beauty Promotion"),
    (r"(?:元宵|lantern festival).*(?:社区|活动时间|community event)|(?:社区|活动时间|community event).*(?:元宵|lantern festival)", "Lantern Festival Community Event"),
    (r"(?:元宵|lantern festival).*(?:团圆|阖家|reunion)|(?:团圆|阖家|reunion).*(?:元宵|lantern festival)|full moon reunion", "Lantern Festival Reunion Greeting"),
    (r"(?:元宵|lantern festival).*(?:安康|健康|wellbeing)|(?:安康|健康|wellbeing).*(?:元宵|lantern festival)", "Lantern Festival Wellbeing Greeting"),
    (r"(?:元宵|lantern festival).*(?:花灯|灯火|华灯|lights?)|(?:花灯|灯火|华灯|lights?).*(?:元宵|lantern festival)", "Lantern Festival Lights Greeting"),
    (r"(?:元宵|lantern festival).*(?:明月|皓月|full moon)|(?:明月|皓月|full moon).*(?:元宵|lantern festival)", "Lantern Festival Full Moon Greeting"),
    (r"new year gala|春节晚宴|新春晚宴", "New Year Gala"),
    (r"马到\s*成(?:功)?|骏业(?:入)?日新|家业兴旺|business thrives", "New Year Business Success Greeting"),
    (r"福气盈门|新春纳吉|福气满盈", "Good Fortune Greeting"),
    (r"万事顺遂|阖家幸福", "Family Happiness Greeting"),
    (r"花火绚烂|new year fireworks", "New Year Fireworks Greeting"),
    (r"鸿运连年|good luck in the year", "New Year Good Luck Greeting"),
    (r"(?:马上发财|财富|富贵|财禄|money|journey to riches|prosperous year)", "New Year Wealth Greeting"),
    (r"(?:马到成功|骏业腾飞|galloping into prosperity|galloping to glory)", "New Year Success Greeting"),
    (r"(?:前程似锦|锦绣前程|glorious future|fortune favors the bold)", "Bright Future Greeting"),
    (r"(?:笑口常开|spring joy|joyful year)", "Joyful New Year Greeting"),
    (r"(?:万福|纳福|五福临门|福满人间)", "Good Fortune Greeting"),
    (r"(?:四海同春|万象更新)", "Spring Renewal Greeting"),
    (r"(?:锦绣山河|国泰民安)", "National Prosperity Greeting"),
    (r"(?:岁岁平安|平安喜乐)", "Peace & Safety Greeting"),
    (r"(?:瑞气盈门|瑞气东来|祥瑞临门)", "Auspicious New Year Greeting"),
    (r"(?:金马迎春|瑞马迎春|鸿运当头|启鸿运)", "Lucky Horse New Year Greeting"),
    (r"(?:宏图大展|glorious beginning)", "Ambitious Future Greeting"),
    (r"(?:瑞兽献瑞|灵骏献瑞)", "Auspicious Zodiac Greeting"),
    (r"(?:glorious era|glorious spring|盛世华章)", "Glorious New Year Greeting"),
    (r"new year grand celebration", "New Year Celebration"),
    (r"春节.*(?:壁纸|背景素材)|(?:壁纸|背景素材).*春节", "Chinese New Year Wallpaper"),
    (r"马年", "Year of the Horse Greeting"),
    (r"蛇年", "Year of the Snake Greeting"),
    (r"龙年", "Year of the Dragon Greeting"),
    (r"兔年", "Year of the Rabbit Greeting"),
    (r"虎年", "Year of the Tiger Greeting"),
    (r"牛年", "Year of the Ox Greeting"),
    (r"鼠年", "Year of the Rat Greeting"),
    (r"猪年", "Year of the Pig Greeting"),
    (r"狗年", "Year of the Dog Greeting"),
    (r"鸡年", "Year of the Rooster Greeting"),
    (r"猴年", "Year of the Monkey Greeting"),
    (r"羊年", "Year of the Goat Greeting"),
    (r"除夕", "New Year's Eve Greeting"),
    (r"大年初一|初一拜年", "First Day New Year Greeting"),
    (r"大年初二|初二拜年", "Second Day New Year Greeting"),
    (r"大年初三|初三拜年", "Third Day New Year Greeting"),
    (r"大年初四|初四拜年", "Fourth Day New Year Greeting"),
    (r"大年初五|初五拜年|迎财神", "God of Wealth Greeting"),
    (r"大年初六|初六拜年", "Sixth Day New Year Greeting"),
    (r"大年初七|初七拜年|人日", "Seventh Day New Year Greeting"),
    (r"大年初八|初八拜年", "Eighth Day New Year Greeting"),
    (r"小年", "Little New Year Greeting"),
    (r"开工大吉|开门红|复工", "Business Reopening Greeting"),
    (r"龙抬头", "Dragon Heads-raising Day Greeting"),
    (r"腊八", "Laba Festival Greeting"),
    (r"重阳", "Double Ninth Festival Greeting"),
    (r"愚人节", "April Fools' Day Greeting"),
    (r"植树节", "Arbor Day Campaign"),
)

GENERIC_CONTENT_SUBJECTS = {
    "Spend-and-save Promotion", "Direct Discount Promotion", "Storewide Discount Promotion",
    "Employee Purchase Promotion", "Gift Promotion", "Coupon Promotion",
    "Cash Voucher Promotion", "Gift Voucher Promotion", "Discount Card Promotion",
    "Sale Price Tag", "Prize Draw Promotion", "Group Buying Promotion",
    "Member Day Promotion", "Clearance Promotion", "Flash Sale Promotion",
    "Pre-sale Promotion", "Anniversary Sale", "Grand Opening Promotion",
    "Trial Opening Promotion", "New Product Launch", "Product Detail Promotion",
    "Product Catalog Promotion", "Electronics & Appliance Promotion", "Food Product Promotion",
    "In-store Promotion", "Beauty & Skincare Promotion", "Beauty Salon Promotion",
    "Fashion & Accessories Promotion", "Home Furnishing Promotion",
    "Industrial Equipment Promotion", "Beauty Salon Campaign", "Beauty Service Promotion",
    "Beauty Industry Promotion",
    "Product Bundle Showcase", "Product Feature Showcase", "Lifestyle Product Showcase",
    "Product Feature Highlight", "Cross-border Product Promotion",
}

GENERIC_SUBTYPES = {
    "presentation_deck", "communication_poster", "xiaohongshu_cover",
    "xiaohongshu_inner_page", "social_media_graphic", "product_poster",
    "ecommerce_main_image", "video_cover", "poster", "social_media_post",
}

SUBJECT_VISUAL_WORDS = re.compile(
    r"\b(?:composition|layout|palette|density|hero-led|product hero|photo collage|"
    r"(?:modern|fashion-forward) treatment|minimal(?:ist|istic)?|"
    r"monochrome|red-toned|blue-toned|orange-toned|high-contrast|low-contrast|"
    r"airy|vibrant|photorealistic|typographic)\b",
    flags=re.IGNORECASE,
)
PINYIN_KEYWORD_MARKERS = re.compile(
    r"xiaohongshuruhe|fenxiang|ruhe(?:zai|zeng|zhao|zheng)|yufang|zhichang|mianyili",
    flags=re.IGNORECASE,
)

_GENERAL_CONTENT_START = next(
    index for index, (_, label) in enumerate(CONTENT_SUBJECT_RULES)
    if label == "Smart Lock Promotion"
)
PRESENTATION_SUBJECT_PATTERNS = tuple(
    (re.compile(pattern, flags=re.IGNORECASE), label)
    for pattern, label in CONTENT_SUBJECT_RULES[:_GENERAL_CONTENT_START]
)
CONTENT_SUBJECT_PATTERNS = tuple(
    (re.compile(pattern, flags=re.IGNORECASE), label)
    for pattern, label in CONTENT_SUBJECT_RULES[_GENERAL_CONTENT_START:]
)
SEMANTIC_REFINEMENT_PATTERNS = tuple(
    (re.compile(pattern, flags=re.IGNORECASE), label)
    for pattern, label in SEMANTIC_REFINEMENT_RULES
)


def fail(message):
    raise SystemExit(f"ERROR: {message}")


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read {path}: {exc}")


def write_json_atomic(path, payload, suffix="subject-v5"):
    temporary = path.with_name(f".{path.name}.{suffix}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def sort_tree(value):
    if not isinstance(value, list):
        return
    if all(isinstance(item, str) for item in value):
        value.sort()
        return
    for item in value:
        if isinstance(item, dict):
            for child in item.values():
                sort_tree(child)
    value.sort(key=lambda item: norm(next(iter(item))) if isinstance(item, dict) and item else "")


def add_catalog_path(catalog, metadata, skill_path):
    scenarios = catalog.setdefault(metadata["type"], [])
    purposes = find_or_add(scenarios, metadata["scenario"])
    domains = find_or_add(purposes, metadata["purpose"])
    subjects = find_or_add(domains, metadata["domain"])
    styles = find_or_add(subjects, metadata["subject"])
    palettes = find_or_add(styles, metadata["visual_styles"][0])
    paths = find_or_add(palettes, metadata["color_palettes"][0])
    if skill_path in paths:
        fail(f"duplicate Skill path while rebuilding catalog: {skill_path}")
    paths.append(skill_path)


def add_vocabulary(used, metadata):
    values = {
        "type": [metadata["type"]],
        "scenario": [metadata["scenario"]],
        "purpose": [metadata["purpose"], *metadata.get("secondary_purposes", [])],
        "domain": [metadata["domain"]],
        "subject": [metadata["subject"], *metadata.get("subject_path", [])],
        "visual_style": metadata["visual_styles"],
        "color_palette": metadata["color_palettes"],
        "content_keywords": metadata.get("content_keywords", []),
        "structure": metadata.get("structure", {}).get("forms", []),
        "style": metadata.get("style", []),
    }
    for facet, facet_values in values.items():
        used[facet].update(value for value in facet_values if isinstance(value, str) and value.strip())


def leaf_key(metadata, subject=None):
    return (
        metadata["type"], metadata["scenario"], metadata["purpose"], metadata["domain"],
        subject or metadata["subject"], metadata["visual_styles"][0], metadata["color_palettes"][0],
    )


def readable_tag(value):
    return str(value).replace("_", " ").replace("&", " & ").title().replace("  ", " ")


def first_rule_label(text, rules):
    for pattern, label in rules:
        if pattern.search(text) if hasattr(pattern, "search") else re.search(pattern, text, flags=re.IGNORECASE):
            return label
    return ""


def best_content_rule_label(text, rules):
    """Prefer a concrete object/topic over a broad product-family fallback."""
    matches = [label for pattern, label in rules if pattern.search(text)]
    return next((label for label in matches if label not in GENERIC_CONTENT_SUBJECTS), matches[0] if matches else "")


def source_semantic_text(metadata):
    """Use source-authored evidence only, excluding generated taxonomy tags."""
    content = str(metadata.get("content") or "")
    title_match = re.search(r"The source title is [“\"]([^”\"]+)[”\"]", content)
    if title_match:
        title = title_match.group(1).strip()
        tail = content.split("Source keywords:", 1)[1] if "Source keywords:" in content else ""
        text = f"{title} {tail}"
    else:
        text = evidence_text(metadata)
    supplemental = SUBJECT_EVIDENCE.get(str(metadata.get("id") or ""), "")
    return " ".join(f"{text} {supplemental}".casefold().split())


TRANSLATED_TITLE_NOISE = re.compile(
    r"\b(?:simple|minimal(?:ist)?|fashion(?:able)?|stylish|trendy|fresh|cute|cartoon|"
    r"illustrat(?:ed|ion)|hand[ -]?drawn|chinese style|retro|vintage|luxury|high[ -]?end|"
    r"cool|gradient|three[ -]?dimensional|3d|real(?:istic)? scene|collage|literary|artistic|"
    r"creative|modern|flat|premium|textured?|morandi|ins style|acid style|light luxury|"
    r"red|blue|green|yellow|orange|purple|pink|black|white|gr[ae]y|brown|gold(?:en)?|"
    r"general(?:-purpose)?(?: type| class)?|universal(?: type)?|horizontal|vertical|square|"
    r"full[ -]?screen|mobile phone|phone|xiaohongshu|little red book|small red book|wechat|"
    r"public account|e-?commerce|cross-border|main image|detail page|long image|graphic|"
    r"poster|cover|inner page|banner|template|material|layout|typesetting|large character|"
    r"big word|physical carrier|marketing with goods|marketing delivery|marketing|promotion|"
    r"publicity|exchange sharing|communication sharing|sharing|wind|style)\b",
    flags=re.IGNORECASE,
)

GENERIC_TRANSLATED_SUBJECTS = {
    "", "General", "General Type", "Activity", "Business", "Product", "Service",
    "Goods", "Sales", "Information", "Introduction", "Content", "Theme", "Design",
}

# These translations are either mistranslations or broad fallback phrases.  A
# concrete source-text rule should beat them, while they remain available when
# the source offers no more specific evidence.
TRANSLATED_SUBJECT_FALLBACKS = {
    "Background Between Live Broadcasts",
    "Beauty & Skincare E-commerce",
    "Beauty & Skincare Promotion",
    "Beauty Industry Promotion",
    "Beauty Salon Promotion",
    "Business Reopening Greeting",
    "Day Of The Armed Forces",
    "Dress Up",
    "Dress Up Styling",
    "Live-stream Overlay",
    "New Year Shopping Promotion",
    "Outfit Styling",
    "Army Day Greeting",
    "Home Furnishings",
    "Industrial Equipment Promotion",
    "First Year Of High School",
    "Photography",
    "Starting The Day",
    "Wedding Invitation Notice",
    "Year Of The Fountain",
    "Year Of The Fountain Promotion",
}


def clean_translated_subject(metadata):
    """Turn a locally translated source title into a short content-only label."""
    value = SOURCE_TITLE_TRANSLATIONS.get(str(metadata.get("id") or ""), "")
    if not value:
        return ""
    value = TRANSLATED_TITLE_NOISE.sub(" ", value)
    value = re.sub(r"\b(?:for|of|the|a|an)\s*$", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:and|with)\s+(?:a|the)?\s*$", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"[^A-Za-z0-9&'’+.-]+", " ", value)
    value = " ".join(value.strip(" .,-_/&").split())
    canonical_phrases = (
        (r"\bvalentines day\b", "Valentine's Day Promotion"),
        (r"\bwomens day\b", "Women's Day Promotion"),
        (r"\b(?:spring|new year).{0,24}\bhorse\b|\bhorse\b.{0,24}\b(?:spring|new year)\b", "Year of the Horse Greeting"),
        (r"\bchinese spring festival\b", "Chinese New Year Greeting"),
        (r"\b618\b.*\bmid-year\b|\bmid-year\b.*\b618\b", "618 Shopping Festival Promotion"),
    )
    for pattern, canonical in canonical_phrases:
        if re.search(pattern, value, flags=re.IGNORECASE):
            return canonical
    value = re.sub(r"^(?:a|an|the)\s+", "", value, flags=re.IGNORECASE)
    words = value.split()
    alpha_words = re.findall(r"[A-Za-z]+", value.casefold())
    repeated_word = max(Counter(alpha_words).values(), default=0) >= 3
    translation_noise = re.search(
        r"\b(?:electrician|electricer|skin-skin|mart-mart|scene-scene|stamp-stamp|"
        r"choose-choose|win-win-win|master map)\b",
        value,
        flags=re.IGNORECASE,
    )
    sentence_like = re.match(
        r"^(?:and|by|for|in|of|on|to|with|without|can|this|that)\b",
        value,
        flags=re.IGNORECASE,
    )
    translated_visual_fallback = SUBJECT_VISUAL_WORDS.search(value)
    if (
        len(words) > 8
        or len(value) > 72
        or value.count("-") > 3
        or repeated_word
        or translation_noise
        or sentence_like
        or translated_visual_fallback
    ):
        return ""
    if value.title() in GENERIC_TRANSLATED_SUBJECTS or len(value) < 3:
        return ""
    label = value.title()
    replacements = {
        "Ai": "AI", "It": "IT", "Ppt": "PPT", "Ootd": "OOTD",
        "Esg": "ESG", "Spa": "Spa", "Java": "Java",
    }
    for before, after in replacements.items():
        label = re.sub(rf"\b{before}\b", after, label)
    return label.strip()


def semantic_detail(metadata):
    text = source_semantic_text(metadata)
    for pattern, label in DETAIL_RULES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return label
    blocked = {
        ascii_tag(metadata.get("subject", "")), ascii_tag(metadata.get("domain", "")),
        ascii_tag(metadata.get("purpose", "")), *GENERIC_DETAIL_TAGS,
    }
    for value in reversed(metadata.get("content_keywords", [])):
        if value and value not in blocked and not value.endswith("_promotion"):
            return readable_tag(value)
    subtype = metadata.get("subtype")
    return readable_tag(subtype) if subtype and subtype not in GENERIC_SUBTYPES else "General Theme"


def semantic_refinement_parts(metadata):
    """Return content-only qualifiers from source-authored evidence."""
    text = source_semantic_text(metadata)
    base_subject = metadata["subject"]
    parts = []

    subject_patterns = (
        PRESENTATION_SUBJECT_PATTERNS
        if metadata.get("type") == "Presentation"
        else CONTENT_SUBJECT_PATTERNS
    )
    content_subject = best_content_rule_label(text, subject_patterns)
    translated_subject = clean_translated_subject(metadata)
    raw_translated_subject = SOURCE_TITLE_TRANSLATIONS.get(str(metadata.get("id") or ""), "")
    base_is_generic = (
        base_subject in GENERIC_CONTENT_SUBJECTS
        or base_subject.startswith("General ")
        or base_subject.endswith(" Collection")
        or base_subject in {
            "Beauty & Skincare", "Fashion Styling", "Food & Dining",
            "Home Interior & Furniture", "Household Goods", "Photography",
            "Retail Promotion", "Social Media Lifestyle Content",
        }
    )
    if (
        content_subject
        and norm(content_subject) not in norm(base_subject)
        and (content_subject not in GENERIC_CONTENT_SUBJECTS or base_is_generic)
    ):
        parts.append(content_subject)
    if (
        translated_subject
        and not (
            content_subject
            and (
                translated_subject in TRANSLATED_SUBJECT_FALLBACKS
                or raw_translated_subject in TRANSLATED_SUBJECT_FALLBACKS
            )
            and norm(translated_subject) != norm(content_subject)
        )
        and norm(translated_subject) not in norm(base_subject)
        and norm(translated_subject) != norm(content_subject)
    ):
        parts.append(translated_subject)
    if not parts:
        for pattern, label in SEMANTIC_REFINEMENT_PATTERNS:
            if pattern.search(text) and norm(label) not in norm(base_subject):
                parts.append(label)

    intent = semantic_detail(metadata)
    if intent not in {"General Theme", "Supporting Graphics"}:
        parts.append(intent)

    audience = first_rule_label(text, AUDIENCE_RULES)
    if audience:
        parts.append(audience)
    return list(dict.fromkeys(part for part in parts if part))


INTENT_SUFFIXES = {
    "Comparison": "Comparison",
    "Review": "Review",
    "Recommendations": "Recommendations",
    "Guide": "Guide",
    "Checklist & Essentials": "Essentials",
    "Tips & Tutorial": "Tips",
    "Knowledge Explainer": "Guide",
    "Notice & Announcement": "Notice",
    "Greeting & Blessing": "Greeting",
    "Discount Promotion": "Promotion",
    "New Product Launch": "Launch",
    "Live-commerce": "Live Sale",
    "Recruitment": "Recruitment",
    "Invitation": "Invitation",
    "Outfit Styling": "Styling",
    "Customer Feedback": "Customer Stories",
    "Photo Story": "Stories",
    "Daily Inspiration": "Inspiration",
    "Quotation": "Quotations",
    "Product Showcase": "Showcase",
    "Presentation Deck": "Presentation",
}

def compact_subject(base, parts, depth):
    selected = parts[:depth]
    audience = next((part for part in selected if part.startswith("For ")), "")
    intent = next((part for part in selected if part in INTENT_SUFFIXES), "")
    specifics = [part for part in selected if part != audience and part != intent]
    primary = specifics[-1] if specifics else base

    contextual_subtypes = {
        "Live-stream Overlay", "Live-stream Background", "Live-stream Preview",
        "Product Detail Promotion", "Product Catalog Promotion", "Holiday Schedule Notice",
    }
    generic_bases = {
        "General Topic", "General Merchandise Promotion", "Social Media Lifestyle Content",
        "Everyday Lifestyle", "General Announcement", "Public Notice", "Food & Dining",
    }
    if primary in contextual_subtypes and base not in generic_bases and norm(base) not in norm(primary):
        if primary == "Holiday Schedule Notice":
            primary = f"{base} Schedule Notice"
        else:
            primary = f"{base} {primary}"

    if audience == "For Children" and base == "Food & Dining":
        primary = "Kids' Meal"
    elif audience and not specifics:
        primary = f"{base} {audience}"

    suffix = INTENT_SUFFIXES.get(intent, "")
    if (
        suffix
        and norm(suffix) not in norm(primary)
        and not ("live" in norm(primary) and "live" in norm(suffix))
        and not ("outfit" in norm(primary) and suffix == "Styling")
        and not ("campaign" in norm(primary) and suffix == "Promotion")
        and not ("promotion" in norm(primary) and suffix == "Promotion")
    ):
        primary = f"{primary} {suffix}"
    if audience and audience != "For Children" and norm(audience) not in norm(primary):
        primary = f"{primary} {audience}"
    return primary


def plan_leaf_splits(metadata_paths):
    """Plan semantic refinements and fail rather than create numbered buckets."""
    records = {}
    base_counts = Counter()
    removed_reference_sets = 0
    keyword_issues = set()
    for metadata_path in metadata_paths:
        original = load_json(metadata_path)
        if "Reference Set" in str(original.get("subject", "")):
            removed_reference_sets += 1
        updated = retag_metadata(original)
        validate_metadata(updated, metadata_path)
        for keyword in updated.get("content_keywords", []):
            if (
                not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", str(keyword))
                or PINYIN_KEYWORD_MARKERS.search(str(keyword))
                or ("_" not in str(keyword) and str(keyword).isalpha() and len(str(keyword)) >= 30)
            ):
                keyword_issues.add(str(keyword))
        base = updated["subject"]
        prefix = (
            updated["type"], updated["scenario"], updated["purpose"], updated["domain"],
            updated["visual_styles"][0], updated["color_palettes"][0],
        )
        records[metadata_path] = {
            "prefix": prefix,
            "base": base,
            "parts": [],
        }
        base_counts[leaf_key(updated)] += 1

    # Most of the library already fits the capacity rule.  Expensive semantic
    # matching is needed only for members of a base leaf that actually exceeds
    # ten paths, which keeps repeated full-library audits practical.
    oversized_base_keys = {key for key, count in base_counts.items() if count > 10}
    for metadata_path, row in records.items():
        type_, scenario, purpose, domain, style, palette = row["prefix"]
        key = type_, scenario, purpose, domain, row["base"], style, palette
        if key in oversized_base_keys:
            row["parts"] = semantic_refinement_parts(retag_metadata(load_json(metadata_path)))

    labels = {path: row["base"] for path, row in records.items()}

    def current_key(path):
        row = records[path]
        type_, scenario, purpose, domain, style, palette = row["prefix"]
        return type_, scenario, purpose, domain, labels[path], style, palette

    def counts_now():
        return Counter(current_key(path) for path in records)

    semantic_refinements = set()
    max_parts = max((len(row["parts"]) for row in records.values()), default=0)
    for depth in range(1, max_parts + 1):
        counts = counts_now()
        oversized = {key for key, count in counts.items() if count > 10}
        if not oversized:
            break
        for path, row in records.items():
            if current_key(path) not in oversized or len(row["parts"]) < depth:
                continue
            labels[path] = compact_subject(row["base"], row["parts"], depth)
            semantic_refinements.add(path)

    counts = counts_now()
    final_counts = counts_now()
    unresolved = [(key, count) for key, count in final_counts.items() if count > 10]
    unresolved.sort(key=lambda item: (-item[1], item[0]))
    plan = {
        path: {
            "subject": labels[path],
            "subject_path": [row["base"]] if labels[path] != row["base"] else [],
        }
        for path, row in records.items()
    }
    subjects = set(labels.values())
    visual_subjects = sorted(label for label in subjects if SUBJECT_VISUAL_WORDS.search(label))
    reference_subjects = sorted(label for label in subjects if "reference set" in label.casefold())
    pinyin_subjects = sorted(
        label for label in subjects
        if PINYIN_KEYWORD_MARKERS.search(label)
        or (" " not in label and label.isalpha() and len(label) >= 30)
    )
    overlong_subjects = sorted(
        label for label in subjects
        if len(label) > 100 or len(re.findall(r"[A-Za-z0-9]+", label)) > 12 or label.count("/") > 1
    )
    quality_issue_count = sum(map(len, (
        visual_subjects, reference_subjects, pinyin_subjects, overlong_subjects, keyword_issues,
    )))
    stats = {
        "removed_reference_set_labels": removed_reference_sets,
        "semantic_subject_refinements": len(semantic_refinements),
        "visual_evidence_refinements": 0,
        "maximum_leaf_size": max(final_counts.values(), default=0),
        "over_limit_leaf_count": len(unresolved),
        "quality_issue_count": quality_issue_count,
        "visual_subject_count": len(visual_subjects),
        "reference_set_subject_count": len(reference_subjects),
        "pinyin_subject_count": len(pinyin_subjects),
        "overlong_subject_count": len(overlong_subjects),
        "invalid_or_pinyin_keyword_count": len(keyword_issues),
        "quality_issue_examples": {
            "visual_subjects": visual_subjects[:30],
            "reference_set_subjects": reference_subjects[:30],
            "pinyin_subjects": pinyin_subjects[:30],
            "overlong_subjects": overlong_subjects[:30],
            "invalid_or_pinyin_keywords": sorted(keyword_issues)[:30],
        },
        "unresolved_examples": [
            {"count": count, "leaf": list(key)} for key, count in unresolved[:30]
        ],
    }
    return plan, stats


def validate_metadata(metadata, metadata_path):
    for key in ("type", "scenario", "purpose", "domain", "subject"):
        if not isinstance(metadata.get(key), str) or not metadata[key].strip():
            fail(f"missing {key}: {metadata_path}")
    for key in ("visual_styles", "color_palettes", "reference_assets"):
        if not isinstance(metadata.get(key), list) or not metadata[key]:
            fail(f"missing {key}: {metadata_path}")


def aliases_for(vocabulary, old_aliases):
    aliases = {facet: {} for facet in vocabulary}
    for facet, values in old_aliases.items():
        if facet not in aliases or not isinstance(values, dict):
            continue
        canonical = {norm(value): value for value in vocabulary[facet]}
        for alias, target in values.items():
            resolved = canonical.get(norm(target))
            if resolved:
                aliases[facet][alias] = resolved
    additions = {
        "scenario": {
            "电商": "E-commerce & Retail Marketing",
            "E-commerce Design": "E-commerce & Retail Marketing",
            "Retail Campaign": "E-commerce & Retail Marketing",
            "Brand Campaign": "Brand & Marketing Communication",
            "Social Media": "Social Media Publishing",
            "Business": "Corporate & Workplace Communication",
            "Education": "Education & Campus Communication",
            "Public Information": "Public Information & Civic Communication",
            "Event": "Event & Celebration Communication",
            "校园教育": "Education & Campus Communication",
            "节日节气": "Holiday & Seasonal Communication",
            "社交媒体": "Social Media Publishing",
            "招聘雇主品牌": "Recruitment & Employer Branding",
        },
        "domain": {
            "消费电子": "Consumer Electronics", "教育校园": "Education & Campus",
            "节日庆典": "Holidays & Celebrations", "美妆个护": "Beauty & Personal Care",
            "服装配饰": "Fashion & Accessories", "食品饮料": "Food & Beverage",
        },
        "purpose": {
            "Product Promotion": "Product Promotion & Sales",
            "E-commerce Main Image": "E-commerce Product Main Image",
            "Price Promotion": "Price & Discount Promotion",
            "Live Stream Promotion": "Live-commerce Promotion",
            "Xiaohongshu Cover": "Xiaohongshu Content Cover",
            "Xiaohongshu Inner Page": "Xiaohongshu Content Page",
            "WeChat Post Graphic": "WeChat Article Graphic",
            "Announcement": "Public Notice & Announcement",
            "Recruitment": "Job Vacancy Promotion",
        },
        "subject": {
            "开学季": "Back-to-School Season", "手机": "Smartphone", "智能手机": "Smartphone",
            "苹果手机": "Apple iPhone", "iPhone": "Apple iPhone", "电脑": "Computer",
            "笔记本电脑": "Laptop Computer", "耳机": "Headphones", "相机": "Digital Camera",
            "摄像头": "Webcam", "家电": "Home Appliance Collection",
        },
    }
    for facet, values in additions.items():
        canonical = {norm(value): value for value in vocabulary.get(facet, [])}
        for alias, target in values.items():
            resolved = canonical.get(norm(target))
            if resolved:
                aliases.setdefault(facet, {})[alias] = resolved
    return aliases


def make_catalog_meta(old_meta, used):
    vocabulary = {facet: sorted(values, key=norm) for facet, values in used.items()}
    meta = {
        "schema_version": SCHEMA_VERSION,
        "classifier_skill_path": old_meta.get("classifier_skill_path", "../classify-design-figure"),
        "hierarchy": [
            {"key": "type", "label": "Type", "label_zh": "设计形式"},
            {"key": "scenario", "label": "Scenario", "label_zh": "使用场景"},
            {"key": "purpose", "label": "Purpose", "label_zh": "传播目的"},
            {"key": "domain", "label": "Domain", "label_zh": "内容领域"},
            {"key": "subject", "label": "Subject", "label_zh": "具体对象或细分主题"},
            {"key": "visual_style", "label": "Visual Style", "label_zh": "视觉风格"},
            {"key": "color_palette", "label": "Color Palette", "label_zh": "主色体系"},
        ],
        "vocabulary": vocabulary,
        "aliases": aliases_for(vocabulary, old_meta.get("aliases", {})),
    }
    return meta


def top(counter, limit=30):
    return dict(sorted(counter.items(), key=lambda item: (-item[1], norm(item[0])))[:limit])


def classify_all(library, old_catalog, apply, subject_plan, split_stats, audit_handle=None):
    metadata_paths = sorted(metadata_files(library))
    if not metadata_paths:
        fail("no Template Skill metadata found")
    try:
        template_paths_by_id(p.parent.relative_to(library).as_posix() for p in metadata_paths)
    except ValueError as error:
        fail(str(error))

    counters = {key: Counter() for key in ("type", "scenario", "purpose", "domain", "subject")}
    changed = Counter()
    used = defaultdict(set)
    catalog = {"_meta": {}}
    samples = defaultdict(list)
    consumer_corrections = []
    missing_assets = []
    missing_skills = []
    old_bad_path = 0
    leaf_counts = Counter()

    for index, metadata_path in enumerate(metadata_paths, 1):
        item_dir = metadata_path.parent
        metadata = load_json(metadata_path)
        if (
            metadata.get("type") == "Poster"
            and metadata.get("scenario") == "Personal"
            and metadata.get("purpose") == "Holiday Greeting"
            and metadata.get("domain") == "Back to School"
        ):
            old_bad_path += 1
        updated = retag_metadata(metadata)
        base_subject = updated["subject"]
        planned = subject_plan[metadata_path]
        updated["subject"] = planned["subject"]
        updated["subject_path"] = planned["subject_path"]
        if re.search(r"\bReference Set\s+\d+\b", updated["subject"], flags=re.IGNORECASE):
            fail(f"non-semantic Reference Set survived refinement: {metadata_path}")
        validate_metadata(updated, metadata_path)
        skill_path = item_dir.relative_to(library).as_posix()
        for key in ("scenario", "purpose", "domain", "subject", "content_keywords", "content", "schema_version"):
            if metadata.get(key) != updated.get(key):
                changed[key] += 1
        for key in counters:
            counters[key][updated[key]] += 1
        add_vocabulary(used, updated)
        add_catalog_path(catalog, updated, skill_path)
        leaf_counts[leaf_key(updated)] += 1

        title = updated.get("content", "")
        if base_subject in SAMPLE_SUBJECTS and len(samples[base_subject]) < 5:
            samples[base_subject].append({
                "skill_path": skill_path,
                "before": [metadata.get("scenario"), metadata.get("purpose"), metadata.get("domain")],
                "after": [updated["scenario"], updated["purpose"], updated["domain"], updated["subject"]],
                "content": title[:260],
            })
        if metadata.get("domain") == "Consumer Electronics" and updated["domain"] != "Consumer Electronics" and len(consumer_corrections) < 20:
            consumer_corrections.append({
                "skill_path": skill_path,
                "after": [updated["domain"], updated["subject"]],
                "content": title[:220],
            })

        skill_file = checked_child(item_dir, TEMPLATE_SKILL_FILENAME)
        if not skill_file.is_file():
            missing_skills.append(skill_path)
        for name in updated["reference_assets"]:
            if not (item_dir / "assets" / name).is_file():
                missing_assets.append(f"{skill_path}/assets/{name}")

        if audit_handle is not None:
            audit_handle.write(json.dumps({
                "skill_path": skill_path,
                "before": {key: metadata.get(key) for key in ("scenario", "purpose", "domain", "subject")},
                "after": {key: updated.get(key) for key in ("scenario", "purpose", "domain", "subject")},
            }, ensure_ascii=False, separators=(",", ":")) + "\n")

        if apply:
            write_json_atomic(metadata_path, updated)
            refresh_generated_skill(skill_file, updated)
            if index % 5000 == 0:
                print(json.dumps({"metadata_updated": index, "total": len(metadata_paths)}), flush=True)

    catalog["_meta"] = make_catalog_meta(old_catalog.get("_meta", {}), used)
    catalog = {"_meta": catalog.pop("_meta"), **dict(sorted(catalog.items(), key=lambda item: norm(item[0])))}
    for key, value in catalog.items():
        if key != "_meta":
            sort_tree(value)

    generic_subjects = sum(
        count for label, count in counters["subject"].items()
        if label.startswith("General ") or label.endswith(" Collection") or label in {"Everyday Lifestyle", "General Topic"}
    )
    summary = {
        "mode": "apply" if apply else "dry-run",
        "target_catalog_schema": SCHEMA_VERSION,
        "target_metadata_schema": METADATA_VERSION,
        "templates": len(metadata_paths),
        "changed_fields": dict(changed),
        "old_bad_back_to_school_path_count": old_bad_path,
        "removed_reference_set_labels": split_stats["removed_reference_set_labels"],
        "semantic_subject_refinements": split_stats["semantic_subject_refinements"],
        "visual_evidence_refinements": split_stats["visual_evidence_refinements"],
        "quality_issue_count": split_stats["quality_issue_count"],
        "visual_subject_count": split_stats["visual_subject_count"],
        "reference_set_subject_count": split_stats["reference_set_subject_count"],
        "pinyin_subject_count": split_stats["pinyin_subject_count"],
        "overlong_subject_count": split_stats["overlong_subject_count"],
        "invalid_or_pinyin_keyword_count": split_stats["invalid_or_pinyin_keyword_count"],
        "maximum_leaf_size": max(leaf_counts.values(), default=0),
        "over_limit_leaf_count": sum(1 for count in leaf_counts.values() if count > 10),
        "generic_or_collection_subject_count": generic_subjects,
        "missing_skill_count": len(missing_skills),
        "missing_asset_count": len(missing_assets),
        "counts": {key: top(value) for key, value in counters.items()},
        "unique_counts": {key: len(value) for key, value in counters.items()},
        "samples": dict(samples),
        "consumer_electronics_false_positive_corrections": consumer_corrections,
    }
    if missing_skills or missing_assets:
        summary["missing_skill_examples"] = missing_skills[:20]
        summary["missing_asset_examples"] = missing_assets[:20]
    if split_stats.get("unresolved_examples"):
        summary["unresolved_examples"] = split_stats["unresolved_examples"]
    if split_stats.get("quality_issue_count"):
        summary["quality_issue_examples"] = split_stats["quality_issue_examples"]
    return catalog, summary


def backup_library(library, migration_dir, metadata_paths):
    backup = migration_dir / "before-subject-v5.zip"
    with zipfile.ZipFile(backup, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        catalog_path = checked_child(library, "catalog.json")
        archive.write(catalog_path, "catalog.json")
        for index, metadata_path in enumerate(metadata_paths, 1):
            archive.write(metadata_path, metadata_path.relative_to(library).as_posix())
            skill_path = checked_child(metadata_path.parent, TEMPLATE_SKILL_FILENAME)
            if skill_path.is_file():
                archive.write(skill_path, skill_path.relative_to(library).as_posix())
            if index % 10000 == 0:
                print(json.dumps({"backup_filesets": index, "total": len(metadata_paths)}), flush=True)
    return backup


def sync_candidate_records(library, migration_dir):
    state_dir = library / ".bulk-archive" / "designkit-aixio"
    report_path = state_dir / "report.jsonl"
    candidate_path = state_dir / "candidate-records.jsonl"
    if not report_path.is_file() or not candidate_path.is_file():
        return 0
    source_paths = {}
    with report_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if isinstance(row.get("source_key"), str) and isinstance(row.get("skill_path"), str):
                source_paths[row["source_key"]] = row["skill_path"]

    backup = migration_dir / "candidate-records-before-subject-v5.jsonl"
    if not backup.exists():
        install_new(candidate_path, backup)

    facets = {
        "type": lambda m: [m["type"]],
        "scenario": lambda m: [m["scenario"]],
        "purpose": lambda m: [m["purpose"], *m.get("secondary_purposes", [])],
        "domain": lambda m: [m["domain"]],
        "subject": lambda m: [m["subject"]],
        "visual_style": lambda m: m["visual_styles"],
        "color_palette": lambda m: m["color_palettes"],
        "content_keywords": lambda m: m.get("content_keywords", []),
        "structure": lambda m: m.get("structure", {}).get("forms", []),
        "style": lambda m: m.get("style", []),
    }
    temporary = candidate_path.with_name(".candidate-records.jsonl.subject-v5.tmp")
    updated_count = 0
    with candidate_path.open("r", encoding="utf-8") as source, temporary.open("w", encoding="utf-8") as destination:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            skill_path = source_paths.get(row.get("source_key"))
            if skill_path:
                metadata = load_json(checked_child(template_directory(library, skill_path), "metadata.json"))
                record = row.setdefault("record", {})
                for key in (
                    "type", "scenario", "purpose", "domain", "subject", "subject_path",
                    "visual_styles", "color_palettes", "secondary_purposes", "content_keywords",
                    "content", "structure", "style",
                ):
                    record[key] = metadata.get(key, [] if key.endswith("s") or key.endswith("path") else "")
                record["vocabulary_decisions"] = [
                    {"facet": facet, "term": value, "action": "reuse", "canonical": value}
                    for facet, get_values in facets.items()
                    for value in get_values(metadata)
                ]
                updated_count += 1
            destination.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    temporary.replace(candidate_path)
    return updated_count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    args.library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args)
    with archive_lock(args.library):
        return run(args)


def run(args):
    library = args.library
    catalog_path = checked_child(library, "catalog.json")
    old_catalog = load_json(catalog_path)
    source_schema = old_catalog.get("_meta", {}).get("schema_version")
    if source_schema not in {"4.0", "5.0"}:
        fail("catalog must use schema_version 4.0 or 5.0")

    if not args.apply:
        metadata_paths = sorted(metadata_files(library))
        subject_plan, split_stats = plan_leaf_splits(metadata_paths)
        _, summary = classify_all(
            library, old_catalog, apply=False, subject_plan=subject_plan, split_stats=split_stats,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    migration_dir = library / ".taxonomy-migrations" / "subject-v5" / stamp
    migration_dir.mkdir(parents=True, exist_ok=False)
    metadata_paths = sorted(metadata_files(library))
    backup = backup_library(library, migration_dir, metadata_paths)
    subject_plan, split_stats = plan_leaf_splits(metadata_paths)
    if split_stats["over_limit_leaf_count"]:
        fail(
            f"{split_stats['over_limit_leaf_count']} leaves still exceed 10 after semantic refinement; "
            "extend the taxonomy rules instead of creating numbered buckets"
        )
    if split_stats["quality_issue_count"]:
        fail(
            f"{split_stats['quality_issue_count']} non-content Subject or keyword labels remain; "
            "fix the reported quality issues before applying"
        )
    audit_path = migration_dir / "changes.jsonl"
    with audit_path.open("w", encoding="utf-8") as audit_handle:
        catalog, summary = classify_all(
            library, old_catalog, apply=True, subject_plan=subject_plan,
            split_stats=split_stats, audit_handle=audit_handle,
        )
    write_json_atomic(catalog_path, catalog)
    summary["candidate_records_updated"] = sync_candidate_records(library, migration_dir)
    summary.update({"source_catalog_schema": source_schema, "backup": str(backup), "audit": str(audit_path)})
    write_json_atomic(migration_dir / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()
