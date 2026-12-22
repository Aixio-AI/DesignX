#!/usr/bin/env python3
"""Archive responsive Landingfolio page screenshots as Web UI Template Skills.

Desktop and mobile screenshots with the same site slug and page type form one
template.  The source manifest supplies titles, industry evidence, dominant
colors, source URLs, file sizes, and SHA-256 hashes.  Every file hash is checked
again before a dry-run or apply operation.
"""

from __future__ import annotations

import argparse
import colorsys
import csv
import hashlib
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

from archive_designkit_aixio import (
    VocabularyManager,
    append_jsonl,
    create_item,
    ensure_catalog_path,
    load_report,
    sort_catalog_tree,
)
from archive_template import (
    asset_digest_from_hashes,
    catalog_templates,
    existing_hash,
    load_json,
    norm,
    validate_record,
)
from backfill_visual_facets import palette_bucket
from library_paths import archive_lock, checked_child, configure_utf8, metadata_files, template_directory, template_key


# The source set is locally verified and contains legitimate long-page captures.
Image.MAX_IMAGE_PIXELS = None


PAGE_PURPOSES = {
    "landing-page": ("Website Landing Page", "website_landing_page"),
    "login": ("User Login", "user_login_page"),
    "signup": ("User Registration", "user_registration_page"),
    "pricing": ("Pricing Plan Presentation", "pricing_page"),
    "about": ("Company & Product Introduction", "about_page"),
    "404": ("Website Error State", "error_state_page"),
    "notfound": ("Website Error State", "error_state_page"),
}

GENERIC_INDUSTRY_TAGS = {
    "", "inspiration", "users", "landing-page", "product", "business",
}

INDUSTRY_TAG_ALIASES = {
    "artificial-intelligence": "artificial_intelligence",
    "design-tools": "design_tools",
    "mobile-app": "mobile_app",
    "social-media": "social_media",
    "real-estate": "real_estate",
    "real estate": "real_estate",
}

DOMAIN_RULES = (
    ({"health", "healthcare", "medical"}, "Medicine & Healthcare"),
    ({"course", "education", "learning"}, "Education & Digital Skills"),
    ({"real-estate", "real estate", "property"}, "Housing & Real Estate"),
    ({"fashion"}, "Fashion & Accessories"),
    ({"store", "ecommerce", "e-commerce", "retail"}, "Retail & Consumer Goods"),
    ({"event"}, "Events & Celebrations"),
    ({"book", "publishing", "gaming"}, "Arts, Media & Culture"),
    ({"fintech", "finance", "accounting", "crypto", "insurance"}, "Finance & Insurance"),
    ({"marketing", "social-media", "crm", "mail", "email", "agency"}, "Advertising, Branding & Media"),
    ({"corporate", "freelance"}, "Business & Professional Services"),
    ({"artificial-intelligence", "design-tools", "software", "saas", "technology", "mobile-app", "wordpress"}, "Software & Digital Products"),
)

# Ordered from narrow capabilities to broader fallbacks.  Labels describe what
# the product or service does; they must never be synthesized from a vendor,
# company, client, site, or brand name.
SERVICE_RULES = (
    ("Kafka Consulting Services", "Business & Professional Services", r"\bkafka\b|event[- ]driven applications?|confluent partner"),
    ("Spend Management Software", "Finance & Insurance", r"spend management|approval workflows.{0,50}corporate cards|bill pay.{0,40}accounting|company spend"),
    ("Cloud Cost Optimization Software", "Software & Digital Products", r"cloud costs?|cloud savings|optimi[sz]e your aws spend|aws bill.{0,40}autopilot"),
    ("AI Workplace Assistant", "Business & Professional Services", r"ai coworker|ai teammate|answer questions.{0,50}automate tasks|assistant.{0,40}(?:slack|teams)"),
    ("Logo Design Software", "Advertising, Branding & Media", r"logo (?:maker|generator)|make your own.{0,30}logo|generate.{0,40}logo designs?"),
    ("Payment Card Issuing Platform", "Finance & Insurance", r"card issuing|issue (?:virtual |payment )?cards?|issuer processor|launch your card product"),
    ("Employee Performance Management Software", "Business & Professional Services", r"performance reviews?|real[- ]time feedback.{0,40}goals|develop their people|employee performance"),
    ("Appointment Scheduling Software", "Business & Professional Services", r"scheduling meetings?|scheduling platform|pick a time to meet|appointment scheduling|booking calendar"),
    ("Video Conferencing API", "Software & Digital Products", r"live video and voice.{0,50}lines of code|video and voice.{0,50}product|video api|video sdk"),
    ("AI Testing Automation", "Software & Digital Products", r"ai testing|ai-powered testing|empower your qa"),
    ("Frontend Deployment Platform", "Software & Digital Products", r"static web publishing|front[- ]end developers?.{0,40}deploy|single-command web publishing"),
    ("Headless Commerce Platform", "Retail & Consumer Goods", r"commerce\.js|customi[sz]e your cart|ecommerce.{0,40}(?:api|hosted stores)|headless commerce"),
    ("B2B Sales Intelligence Software", "Business & Professional Services", r"marketing data engine|data to power your entire business|identify.{0,40}future prospects"),
    ("Payment Automation Software", "Finance & Insurance", r"bill, manage, and automate your payments|payments for your business|automate.{0,30}payments"),
    ("Email Client Software", "Business & Professional Services", r"modern email|email platform.{0,50}communications|email client"),
    ("Customer Support Software", "Business & Professional Services", r"convert, support, and delight|support inbox|customer support|help ?desk"),
    ("Popup Marketing Software", "Advertising, Branding & Media", r"popup builder|website popups?|build email lists.{0,40}visitors"),
    ("Visual Communication Software", "Business & Professional Services", r"sharable videos, gifs, and screenshots|visual communication|annotate.{0,40}screenshots"),
    ("Knowledge Management Software", "Business & Professional Services", r"collaborative wiki|team's knowledge, docs, and notes|collective brain|company wiki"),
    ("Developer Documentation Platform", "Software & Digital Products", r"developer hubs?|api documentation|developer documentation|documentation portal"),
    ("Data Pipeline Software", "Software & Digital Products", r"data science pipelines?|jupyter workflow|build pipelines"),
    ("Mobile Event App Builder", "Events & Celebrations", r"mobile event app|conference app|event agenda app"),
    ("NFT Community Platform", "Arts, Media & Culture", r"nft collectors?|nft community|members only.{0,30}nft"),
    ("Payment Processing Platform", "Finance & Insurance", r"payment processor|payment processing|payments dashboard|transactions.{0,40}subscriptions"),
    ("Pricing & Packaging Software", "Finance & Insurance", r"pricing and packaging|pricing workflow|pricing page.{0,40}billing"),
    ("Drag-and-drop Component Library", "Software & Digital Products", r"drag ?& ?drop library|draggable.{0,40}library|dom reordering"),
    ("Database Development Tools", "Software & Digital Products", r"object[- ]relational mapper|next-generation orm|open source orm|database toolkit"),
    ("API Gateway Platform", "Software & Digital Products", r"service connectivity|api gateway|service mesh|ingress.{0,40}kubernetes"),
    ("Serverless Backend Platform", "Software & Digital Products", r"backend in the browser|production-ready api endpoints|serverless backend|backend without infrastructure"),
    ("Data Query Software", "Software & Digital Products", r"lightning-fast editor.{0,40}query|sql editor|querying.{0,40}data|data query"),
    ("Customer Education Software", "Education & Digital Skills", r"guided product training videos|self[- ]serve experience.{0,50}training|product education"),
    ("Web Analytics Software", "Advertising, Branding & Media", r"privacy-friendly analytics|analytics tool for websites|website analytics|web analytics"),
    ("User Research Software", "Software & Digital Products", r"remote testing|user tests and surveys|rapid.{0,20}testing|user research|usability testing"),
    ("Subscription Analytics Software", "Finance & Insurance", r"baremetrics|subscription analytics|saas metrics|recurring revenue"),
    ("Sales Funnel Builder", "Advertising, Branding & Media", r"high-converting funnels|funnel builder|build.{0,30}funnels"),
    ("Product Analytics Software", "Software & Digital Products", r"product intelligence|product analytics|funnel analysis|customer data.{0,50}product experiences"),
    ("Startup Analytics Software", "Business & Professional Services", r"understand your startup|startup.{0,40}data tool|startup analytics"),
    ("Crowdfunding Management Software", "Finance & Insurance", r"crowdfunding|campaign.{0,80}backers?|backers?.{0,80}creators?"),
    ("Podcast Production Software", "Arts, Media & Culture", r"create a podcast|podcast (?:editor|production|recording)|edit audio by editing text|text to speech.{0,80}podcast"),
    ("Screenshot Software", "Software & Digital Products", r"screenshots? (?:speak|tool|app)|capture your .{0,80}screen|screenshot.{0,80}share|screen capture utility"),
    ("Visual Feedback Software", "Software & Digital Products", r"visual feedback|feedback on (?:websites?|files?|designs?)|comment.{0,80}on.{0,80}(?:websites?|files?|designs?)|client feedback"),
    ("Workspace App Organizer", "Software & Digital Products", r"all your apps.{0,80}one|apps and emails.{0,80}one|streamlining your accounts|organize.{0,80}desktop apps"),
    ("Website Security Software", "Software & Digital Products", r"secure your website|website.{0,80}malware|website security|hacked websites?|protect.{0,80}website.{0,80}hackers?"),
    ("Data Import Software", "Software & Digital Products", r"files? to live databases?|import files?.{0,80}database|csv.{0,80}database|spreadsheet.{0,80}database"),
    ("Product Feedback Software", "Software & Digital Products", r"product feedback|user requests?.{0,80}product|feature requests?|feedback loop.{0,80}users?|inform product decisions"),
    ("Product Roadmap Software", "Software & Digital Products", r"product roadmap|product strategy|roadmap.{0,80}teams?|prioriti[sz]e.{0,80}features?"),
    ("Social Proof Marketing Software", "Advertising, Branding & Media", r"social proof|trusted notifications?|recent sales notifications?|increase trust.{0,80}sales"),
    ("Text Expansion Software", "Business & Professional Services", r"canned responses?|text expan(?:der|sion)|saved replies|reusable text snippets"),
    ("Meeting Management Software", "Business & Professional Services", r"meeting agendas?|meeting notes?|better meetings?|record decisions.{0,80}accountable|meeting management"),
    ("Genealogy Platform", "Lifestyle & Consumer Services", r"genealogy|family tree|family history|ancestry.{0,80}dna"),
    ("Flight Protection Service", "Travel & Tourism", r"flight protection|flight disruptions?|rebook.{0,80}flight|travel disruption"),
    ("Corporate Travel Service", "Travel & Tourism", r"corporate travel|business travel|book the best travel for your team|manage travel"),
    ("Grocery List & Recipe App", "Lifestyle & Consumer Services", r"grocery (?:shopping )?list|organize your recipes?|shared.{0,80}shopping list"),
    ("Research & Bookmarking Software", "Software & Digital Products", r"research notes?|organize.{0,80}bookmarks?|save.{0,80}websites?|visual(?:ly)? organize content|tool for thought"),
    ("Workforce Management Software", "Business & Professional Services", r"workforce management|support teams.{0,80}forecasts|employee scheduling|forecasts, schedules, and analytics"),
    ("Business Name Generator", "Business & Professional Services", r"business name generator|generate.{0,80}business names?|domain availability.{0,80}business"),
    ("Software Subscription Service", "Retail & Consumer Goods", r"membership.{0,80}mac apps|apps? subscription|curated.{0,80}apps|one subscription.{0,80}apps"),
    ("Desktop Utility Software", "Software & Digital Products", r"drive manager for mac|mac utility|menu bar.{0,80}(?:ports?|drive|app)|manage ports|clean.{0,80}mac"),
    ("Rich Text Editor Component", "Software & Digital Products", r"rich text editor|wysiwyg editor|text editor.{0,80}api"),
    ("Chat API Platform", "Software & Digital Products", r"chat api|chat sdk|add chat.{0,80}websites?|in[- ]app chat api"),
    ("Web Scraping Software", "Software & Digital Products", r"web scraping|scraping api|extract data.{0,80}websites?|web crawler|scrape.{0,80}web"),
    ("Retail Management Software", "Retail & Consumer Goods", r"retail management|point of sale|\bpos system|manage.{0,80}retail|retail platform"),
    ("Email Verification Software", "Advertising, Branding & Media", r"email verification|email cleaning|verify.{0,80}emails?|email deliverability"),
    ("Direct Mail Marketing Services", "Advertising, Branding & Media", r"direct mail|postcard.{0,80}marketing|design, print.{0,80}measure|mail campaign"),
    ("Client Status Reporting Software", "Business & Professional Services", r"status update tool|client updates?|project status reports?|updates acknowledged"),
    ("Venture Capital Investment Services", "Finance & Insurance", r"venture capital|source of capital|we are investors|investment firm|fund.{0,80}entrepreneurs"),
    ("Employee Equity Planning Services", "Finance & Insurance", r"employee stock options?|options exercise|startup equity|analyze your equity"),
    ("Workplace Analytics Software", "Business & Professional Services", r"people count|occupancy analytics|workplace analytics|space utilization|capacity.{0,80}sensor"),
    ("Relocation Job Platform", "Careers & Employment", r"jobs?.{0,80}relocation|relocation packages?|job relocation|relocate.{0,80}tech jobs"),
    ("Legal Document Management Software", "Business & Professional Services", r"create, sign, manage.{0,80}documents?|intelligent documents?|less paperwork|document automation"),
    ("Digital Banking Platform", "Finance & Insurance", r"digital banking|mobile banking|online banking.{0,80}credit union|banking experience"),
    ("Online Payment Checkout Software", "Finance & Insurance", r"accept payments.{0,80}website|checkout page|sell products, subscriptions.{0,80}tickets|payment checkout"),
    ("Website Conversion Audit Services", "Advertising, Branding & Media", r"website conversion audit|conversion audit|website audit.{0,80}sales"),
    ("Customer Journey Optimization Software", "Advertising, Branding & Media", r"optimi[sz]e your customer journey|customer journey.{0,80}data|customer[- ]centric.{0,80}experiments"),
    ("Content Promotion Software", "Advertising, Branding & Media", r"content promotion|social media shares|promote.{0,80}content|traffic to your content"),
    ("Customer Engagement Software", "Advertising, Branding & Media", r"customer journey across every channel|customer engagement platform|in[- ]app messages?|engage your customers"),
    ("Conversational Marketing Software", "Advertising, Branding & Media", r"conversational marketing|capture.{0,80}qualify.{0,80}leads|marketing and sales platform.{0,80}chat"),
    ("Marketing Performance Monitoring Software", "Advertising, Branding & Media", r"marketing security|marketing performance.{0,80}monitor|marketing stack.{0,80}risks?|marketing monitoring"),
    ("Browser Start Page Builder", "Software & Digital Products", r"personal frontpage|new[- ]tab page|browser start page|customi[sz]e.{0,80}browser.{0,80}page"),
    ("Developer Resource Library", "Software & Digital Products", r"resources shared by the community|developer resources?|code components?|ui components? library"),
    ("Customer Communication Hub", "Business & Professional Services", r"unify all your communication channels|shared inbox|omnichannel inbox|customer conversations?.{0,80}one place"),
    ("AI Chatbot Software", "Business & Professional Services", r"ai chatbot|bots?.{0,60}customer support|automated.{0,60}lead generation|build (?:a |your )?(?:chat)?bot"),
    ("Form Chatbot Software", "Business & Professional Services", r"collect\.chat|chatbot forms?|conversational forms?|collect.{0,80}human friendly"),
    ("Remote Software Talent Service", "Careers & Employment", r"remote engineers?|software talent|engineering teams?.{0,80}days|hire.{0,80}developers?|developers are.{0,80}everywhere"),
    ("Unlimited Design Subscription", "Advertising, Branding & Media", r"unlimited design|design subscription|design requests?.{0,80}unlimited|netflix for .{0,80}design"),
    ("Brand Asset Management Software", "Advertising, Branding & Media", r"visual home for your brand|living style guides?|asset libraries?|brand assets?"),
    ("Audio & Video Messaging Software", "Business & Professional Services", r"say it with video|video messages?|record.{0,80}message|async video|voice.{0,80}presentation"),
    ("Interactive Presentation Software", "Software & Digital Products", r"interactive presentations?|presentations?.{0,80}voice|share.{0,80}presentations?|pdf.{0,80}voice"),
    ("Professional Email Assistant", "Business & Professional Services", r"professional communication|email replies?|reply assistant|communicate like a pro|write.{0,80}email"),
    ("B2B Outreach Software", "Business & Professional Services", r"b2b outreach|outbound sales work|sales outreach|find.{0,80}employees.{0,80}company"),
    ("Habit Tracking App", "Lifestyle & Consumer Services", r"habit tracker|build new habits|daily goals|recurrent habits"),
    ("Digital Will Service", "Business & Professional Services", r"write.{0,80}your will|establish a will|online will|estate planning"),
    ("Online Assessment Service", "Education & Digital Skills", r"iq test|online assessment|personality test|aptitude test"),
    ("Digital Collectibles Platform", "Arts, Media & Culture", r"digital collectibles?|collect.{0,80}digital art|trading cards?"),
    ("Video Conferencing API", "Software & Digital Products", r"video api|video sdk|build.{0,80}video calls?|video infrastructure"),
    ("UI Template Library", "Software & Digital Products", r"ui templates?|dashboard templates?|app landing page templates?|ui kits?|design kit"),
    ("Parenting Support App", "Lifestyle & Consumer Services", r"parenting.{0,80}app|parents?.{0,80}children|family.{0,80}parenting|parenting with"),
    ("Event Discovery Platform", "Events & Celebrations", r"discover events?|events? near you|event listings?|find.{0,80}events"),
    ("Financial Notification Software", "Finance & Insurance", r"financial alerts?|cash notifications?|payment notifications?|transaction alerts?"),
    ("Blockchain Developer Platform", "Finance & Insurance", r"blockchain api|web3 developer|ethereum.{0,80}api|blockchain infrastructure"),
    ("E-commerce Development Services", "Retail & Consumer Goods", r"ecommerce agency|e[- ]commerce development|shopify agency|commerce experience agency"),
    ("User Research Software", "Software & Digital Products", r"user testing platform|talk to your users|actionable insights.{0,50}prototype|prototype testing|usability testing"),
    ("Mobile App Development Framework", "Software & Digital Products", r"ionic framework|framework.{0,50}mobile apps?|mobile app framework|app development framework"),
    ("Design Asset Library", "Advertising, Branding & Media", r"pack of 3d elements|design elements?.{0,40}figma|creative asset pack|3d graphics?.{0,40}(?:apps|websites|presentations)"),
    ("SaaS Product Design Services", "Advertising, Branding & Media", r"saas ui/ux design|saas product design|ui/ux design.{0,40}(?:service|studio|when you need it)"),
    ("Responsive Website Builder", "Software & Digital Products", r"build outstanding.{0,30}sites|fluid sites.{0,50}breakpoint|responsive website builder"),
    ("Design System Library", "Software & Digital Products", r"\bdesign system\b|interface design screens|userflow and annotation kit"),
    ("Product Mockup Software", "Software & Digital Products", r"create mockups?|mockup (?:generator|software|studio)|design.{0,60}mockups? online"),
    ("Character Illustration Tool", "Arts, Media & Culture", r"character posing|character illustration|design a character|pose.{0,40}character"),
    ("Product Announcement Software", "Advertising, Branding & Media", r"product announcements?|release notes?|changelog.{0,40}widget|newsfeed.{0,40}widgets?|what'?s new.{0,40}updates"),
    ("Design System Library", "Software & Digital Products", r"design system.{0,60}(?:components?|styles?)|userflow and annotation kit|ui component library"),
    ("Pattern Design Software", "Software & Digital Products", r"create.{0,40}patterns?|pattern generator|pattern editor|seamless patterns?"),
    ("Design Project Management Software", "Software & Digital Products", r"organize.{0,60}design (?:projects?|screens?)|store and share.{0,60}design|design project management"),
    ("Mobile App Development Framework", "Software & Digital Products", r"mobile app framework|app development framework|build.{0,60}ios.{0,60}android|cross[- ]platform.{0,40}framework"),
    ("Desktop App Development Software", "Software & Digital Products", r"web app to desktop app|desktop app.{0,30}minutes|electron developer|build.{0,40}desktop apps?"),
    ("Job Search Platform", "Careers & Employment", r"job search|twice the interviews?|find.{0,30}job|career search"),
    ("Scholarship Management Platform", "Education & Digital Skills", r"scholarships? and grants?|create a grant|scholarship platform"),
    ("Shopping Assistant App", "Retail & Consumer Goods", r"shopping assistant|shop better|track.{0,50}packages?.{0,50}shopping"),
    ("Consumer Electronics Store", "Retail & Consumer Goods", r"chargers?.{0,60}add to cart|tech accessories|electronics store|iphone charger"),
    ("Self-care Coaching App", "Medicine & Healthcare", r"self care|improve yourself.{0,50}everyday life|personal wellbeing app"),
    ("Pediatric Care Technology", "Medicine & Healthcare", r"children during medical treatment|hospitalized children|pediatric.{0,40}technology|robot companion for children"),
    ("Online Dating App", "Lifestyle & Consumer Services", r"dating app|speed dating|meet.{0,40}singles?|find.{0,30}date"),
    ("Cashback Rewards App", "Finance & Insurance", r"cash back|cashback|shopping rewards?|earn.{0,40}when.{0,40}shop"),
    ("Virtual Pet App", "Arts, Media & Culture", r"virtual pet|pet for your apple watch|hatch.{0,40}creature"),
    ("Meeting Recording Software", "Business & Professional Services", r"record, transcribe, clip|meeting recording|record.{0,30}zoom|meeting transcription"),
    ("Handwritten Direct Mail Service", "Advertising, Branding & Media", r"handwritten notes|pen and ink.{0,30}cards|handwriting.{0,40}mail|cards.{0,30}at scale"),
    ("Custom Eyewear Service", "Retail & Consumer Goods", r"custom[- ]tailored eyewear|glasses.{0,40}measured|eyewear.{0,40}app|custom glasses"),
    ("Productivity Status Device", "Retail & Consumer Goods", r"busy status|pomodoro.{0,30}device|led pixel.{0,40}message|status bar.{0,30}device"),
    ("Digital Game Platform", "Arts, Media & Culture", r"mobile game|games? convention|single player|game.{0,40}app store"),
    ("Music Discovery Platform", "Arts, Media & Culture", r"music discovery|discover.{0,40}songs?|artists?.{0,40}listeners?|find your fans"),
    ("Aerospace Technology", "Engineering & Technology", r"supersonic (?:jet|travel|flight)|aircraft technology|aviation technology"),
    ("Water-saving Home Products", "Retail & Consumer Goods", r"shower system|water[- ]saving.{0,40}shower|home water products?"),
    ("Video Form Software", "Business & Professional Services", r"video forms?|videoask|asynchronous video.{0,40}form|video questionnaire"),
    ("Hybrid Workplace Scheduling Software", "Business & Professional Services", r"hybrid work coordination|schedule office time|workplace scheduling|desk booking"),
    ("Subscription Management Software", "Finance & Insurance", r"manage.{0,40}subscriptions?|track.{0,40}subscriptions?|cancel or upgrade.{0,40}services|subscription management"),
    ("Video Download Software", "Software & Digital Products", r"download youtube videos?|video downloader|download.{0,40}mp4.{0,30}mp3"),
    ("File Organization Software", "Software & Digital Products", r"organise your mac|organize.{0,40}files|file organizer|move files.{0,40}mac"),
    ("Collaborative Email Software", "Business & Professional Services", r"bring your email to life|email.{0,60}reactions.{0,40}comments|collaborative email"),
    ("Website Change Monitoring Software", "Software & Digital Products", r"tracking website updates|monitor.{0,40}page.{0,40}changes|website change|page change alerts?"),
    ("App Testing Community", "Software & Digital Products", r"app testers?|community.{0,60}test your app|browse tests|mobile beta testing"),
    ("Team Progress Reporting Software", "Business & Professional Services", r"daily check[- ]ins|team progress|progress reports?.{0,40}teams?|team.{0,30}in[- ]sync"),
    ("Web Intelligence Platform", "Business & Professional Services", r"index the web|internet into a structured database|web data.{0,40}companies|domains available.{0,40}data"),
    ("Daily Planning Software", "Business & Professional Services", r"plan your day|daily planner|organize your day|day planning"),
    ("Form Backend Service", "Software & Digital Products", r"collect form submissions|html form.{0,60}notifications|form backend|form endpoint"),
    ("Failed Payment Recovery Software", "Finance & Insurance", r"failed payment|payment recovery|recover.{0,50}subscription revenue|involuntary churn"),
    ("Personal Budgeting Software", "Finance & Insurance", r"personal budget|track your money|budgeting app|local[- ]first finance"),
    ("Customer Voting Software", "Business & Professional Services", r"customer voting|voting board|users? vote|idea voting"),
    ("Product Adoption Software", "Software & Digital Products", r"product[- ]led growth|in[- ]product engagement|user onboarding|product adoption|onboarding flows?"),
    ("Workspace Search Software", "Business & Professional Services", r"search across your tools|work hub|unified workspace search|find.{0,40}across.{0,40}apps"),
    ("Business Formation Services", "Business & Professional Services", r"form (?:an? |your )?(?:llc|company|business)|business formation|registered agent"),
    ("Freelancer Insurance Services", "Finance & Insurance", r"insurance for freelancers?|freelance insurance|self[- ]employed insurance"),
    ("Coworking Space Membership", "Business & Professional Services", r"coworking|co-working|shared workspace|workspace membership"),
    ("Healthcare Quality Reporting Software", "Medicine & Healthcare", r"\bmips\b|\bhedis\b|quality reporting for payers|healthcare quality reporting"),
    ("Telehealth Platform", "Medicine & Healthcare", r"telehealth|telemedicine|virtual care|online doctor|video consultation"),
    ("Mental Health Services", "Medicine & Healthcare", r"mental health|therap(?:y|ist)|counsel(?:ing|ling)|emotional wellbeing"),
    ("Patient Management Software", "Medicine & Healthcare", r"patient management|patient engagement|medical practice|clinical workflow|electronic health record|\behr\b"),
    ("Fitness & Wellness Platform", "Medicine & Healthcare", r"fitness app|workout|personal trainer|wellness platform|health coaching|meditation"),
    ("Profile Picture Generator", "Software & Digital Products", r"profile picture maker|profilepicture|\bpfp\b|avatar generator"),
    ("AI Image Generation Software", "Software & Digital Products", r"ai image generator|generate images? with ai|text[- ]to[- ]image|artificial intelligence.{0,80}images?"),
    ("Dynamic Image Generation Software", "Advertising, Branding & Media", r"dynamic images?|image generation api|automated images?|generate (?:social|marketing) images?|visual automation"),
    ("Video Creation Software", "Advertising, Branding & Media", r"video (?:maker|creation|editor)|create videos?|video production platform|personalized video"),
    ("Motion Design Software", "Software & Digital Products", r"motion design|motion graphics|animation (?:tool|software|platform)|interactive animations?"),
    ("Photo Editing Software", "Software & Digital Products", r"photo editor|photo editing|remove (?:the )?background|image editing|retouch"),
    ("Screen Recording Software", "Software & Digital Products", r"screen record|screen capture|video messages?|record your screen|screenshot annotation"),
    ("Icon & Illustration Library", "Arts, Media & Culture", r"icon (?:set|library|pack)|vector icons?|illustration library|illustrations? for (?:your|web)|iconfinder"),
    ("Stock Media Library", "Arts, Media & Culture", r"stock (?:photos?|images?|video|music)|royalty[- ]free|creative assets? library"),
    ("Font & Typography Library", "Arts, Media & Culture", r"font library|typeface|typography resources?|web fonts?"),
    ("Design Asset Marketplace", "Advertising, Branding & Media", r"design assets? marketplace|templates? marketplace|creative marketplace|graphics? marketplace"),
    ("Graphic Design Marketplace", "Advertising, Branding & Media", r"graphic design marketplace|hire.{0,80}designers?|design contest|freelance design"),
    ("Design & Prototyping Software", "Software & Digital Products", r"prototyp(?:e|ing)|interface design tool|ui design tool|collaborative design|design software|design systems?"),
    ("Diagramming Software", "Software & Digital Products", r"diagram(?:ming)?|flowchart|mind map|whiteboard platform|visual workspace"),
    ("Presentation Design Software", "Software & Digital Products", r"presentation (?:maker|software|design)|create presentations?|slide deck"),
    ("Brand Asset Management Software", "Advertising, Branding & Media", r"brand asset|brand management|brand guidelines|digital asset management|\bdam\b"),
    ("Design Handoff Software", "Software & Digital Products", r"design handoff|design to code|inspect design files?|developer handoff"),
    ("Website Inspiration Library", "Advertising, Branding & Media", r"website inspiration|landing page inspiration|design inspiration gallery|curated websites"),
    ("Portfolio Website Builder", "Software & Digital Products", r"portfolio (?:website|builder)|build your portfolio|creative portfolio"),
    ("Website Builder Software", "Software & Digital Products", r"website builder|build (?:a |your )?website|no[- ]code website|visual web development|create websites"),
    ("Landing Page Builder", "Advertising, Branding & Media", r"landing page builder|build landing pages|conversion landing pages"),
    ("Content Management System", "Software & Digital Products", r"content management system|headless cms|\bcms\b|manage website content"),
    ("WordPress Plugin", "Software & Digital Products", r"wordpress plugin|plugin for wordpress|wordpress theme"),
    ("Form & Survey Software", "Software & Digital Products", r"form builder|online forms?|survey (?:builder|software|platform)|questionnaire|collect responses"),
    ("Appointment Scheduling Software", "Business & Professional Services", r"appointment scheduling|booking calendar|schedule meetings?|book appointments?|scheduling software"),
    ("Event Management Platform", "Events & Celebrations", r"event management|event platform|event registration|organize events?|event planning"),
    ("Webinar Platform", "Events & Celebrations", r"webinar|virtual events?|online events? platform"),
    ("Membership Management Software", "Business & Professional Services", r"membership management|membership platform|member community|paid membership"),
    ("Online Course Platform", "Education & Digital Skills", r"online course|course platform|create.{0,80}courses?|sell.{0,80}courses?|learning management system|\blms\b"),
    ("Coding Education Platform", "Education & Digital Skills", r"learn to code|coding course|programming lessons?|developer education|coding school"),
    ("Design Education Platform", "Education & Digital Skills", r"design course|design school|learn (?:ui|ux|design)|design masterclass"),
    ("Professional Learning Platform", "Education & Digital Skills", r"online learning|learning platform|upskill|professional education|masterclass|training platform"),
    ("Community Platform", "Software & Digital Products", r"community platform|online community|community for (?:founders|creators|teams)|member community"),
    ("Creator Monetization Platform", "Advertising, Branding & Media", r"creator monetization|monetize your audience|sell digital products|creator business|membership for creators"),
    ("Digital Publishing Platform", "Arts, Media & Culture", r"digital publishing|publishing platform|publish (?:your|a) (?:book|newsletter|content)|online publication"),
    ("Newsletter Publishing Software", "Advertising, Branding & Media", r"newsletter (?:platform|software|builder)|publish.{0,80}newsletter|email newsletter"),
    ("Writing Assistant Software", "Software & Digital Products", r"writing assistant|grammar checker|improve your writing|ai writing|writing software"),
    ("Copywriting Services", "Advertising, Branding & Media", r"copywriting service|copywriter|website copy|sales copy"),
    ("Content Operations Platform", "Advertising, Branding & Media", r"content operations|content workflow|content collaboration|editorial workflow"),
    ("Social Media Management Software", "Advertising, Branding & Media", r"social media management|schedule social|social media scheduler|publish.{0,80}social media|social posts?"),
    ("Influencer Marketing Platform", "Advertising, Branding & Media", r"influencer marketing|creator campaign|find influencers?|influencer platform"),
    ("Social Listening Software", "Advertising, Branding & Media", r"social listening|brand mentions?|media monitoring|monitor.{0,80}mentions?|online conversations"),
    ("SEO Rank Tracking Software", "Advertising, Branding & Media", r"rank tracking|keyword rank|seo software|seo platform|search engine optimization|backlink"),
    ("Conversion Optimization Software", "Advertising, Branding & Media", r"conversion optimization|\bcro\b|a/b test|split test|increase conversions?|website personalization"),
    ("Referral Marketing Software", "Advertising, Branding & Media", r"referral (?:program|marketing)|refer[- ]a[- ]friend|customer referrals?"),
    ("Affiliate Marketing Platform", "Advertising, Branding & Media", r"affiliate marketing|affiliate program|partner marketing"),
    ("Advertising Management Software", "Advertising, Branding & Media", r"advertising platform|ad management|manage.{0,80}ads|digital advertising|campaign management"),
    ("Email Marketing Software", "Advertising, Branding & Media", r"email marketing|email campaigns?|newsletter automation|email newsletter|send.{0,80}emails?"),
    ("Marketing Automation Software", "Advertising, Branding & Media", r"marketing automation|automate.{0,80}marketing|growth marketing platform|campaign automation"),
    ("Lead Generation Software", "Advertising, Branding & Media", r"lead generation|generate leads?|prospecting|identify website visitors?|sales leads?"),
    ("B2B Sales Intelligence Software", "Business & Professional Services", r"sales intelligence|b2b data|company data|contact data|buyer intent|enrich.{0,80}leads?"),
    ("Sales Engagement Software", "Business & Professional Services", r"sales engagement|sales outreach|outbound sales|sales sequences?|close more deals"),
    ("CRM Software", "Business & Professional Services", r"customer relationship management|\bcrm\b|sales pipeline|manage.{0,80}customers?"),
    ("Customer Data Platform", "Advertising, Branding & Media", r"customer data platform|\bcdp\b|unified customer data|customer profiles?"),
    ("Customer Feedback Software", "Business & Professional Services", r"customer feedback|feature requests?|feedback management|collect.{0,80}feedback|customer insights"),
    ("User Research Software", "Software & Digital Products", r"user research|usability testing|prototype testing|research participants?|product research"),
    ("Product Analytics Software", "Software & Digital Products", r"product analytics|user analytics|digital experience analytics|understand.{0,80}users?|user behavior"),
    ("Web Analytics Software", "Advertising, Branding & Media", r"web analytics|website analytics|traffic analytics|visitor analytics"),
    ("Subscription Analytics Software", "Finance & Insurance", r"subscription analytics|saas metrics|monthly recurring revenue|\bmrr\b|revenue analytics"),
    ("Business Intelligence Software", "Business & Professional Services", r"business intelligence|\bbi platform\b|analytics dashboard|decision intelligence"),
    ("Data Visualization Software", "Software & Digital Products", r"data visualization|visualize.{0,80}data|interactive charts?|data storytelling"),
    ("Data Integration Platform", "Software & Digital Products", r"data integration|connect.{0,80}data|etl|reverse etl|data pipelines?|sync.{0,80}data"),
    ("Data Catalog Software", "Software & Digital Products", r"data catalog|data discovery|metadata management|data lineage"),
    ("Search & Discovery API", "Software & Digital Products", r"search api|search and discovery|site search|hosted search|search infrastructure"),
    ("API Development Platform", "Software & Digital Products", r"api platform|build apis?|api development|api management|developer api"),
    ("Communications API Platform", "Software & Digital Products", r"communications? api|sms api|voice api|email api|programmable communications?|customer communications? platform"),
    ("Payment Infrastructure", "Finance & Insurance", r"payment infrastructure|payment api|accept payments?|payment processing|payments platform"),
    ("Identity & Access Management", "Software & Digital Products", r"identity and access|identity platform|authentication|single sign[- ]on|\bsso\b|user management"),
    ("Security Compliance Software", "Software & Digital Products", r"security compliance|soc 2|iso 27001|compliance automation|audit readiness"),
    ("Cloud Security Platform", "Software & Digital Products", r"cloud security|application security|cybersecurity platform|secure.{0,80}cloud|security posture"),
    ("Password Management Software", "Software & Digital Products", r"password manager|manage passwords?|secrets management|credential management"),
    ("Privacy Management Software", "Software & Digital Products", r"privacy management|cookie consent|gdpr|data privacy|consent management"),
    ("Application Monitoring Software", "Software & Digital Products", r"application monitoring|performance monitoring|observability|uptime monitoring|monitor.{0,80}applications?"),
    ("Error Monitoring Software", "Software & Digital Products", r"error monitoring|exception tracking|crash reporting|track.{0,80}errors?"),
    ("Testing Automation Software", "Software & Digital Products", r"test automation|automated testing|software testing|browser testing|continuous testing"),
    ("Feature Management Platform", "Software & Digital Products", r"feature flags?|feature management|gradual rollout|product experimentation"),
    ("DevOps Platform", "Software & Digital Products", r"devops|continuous integration|continuous delivery|\bci/cd\b|software delivery platform"),
    ("Frontend Deployment Platform", "Software & Digital Products", r"frontend cloud|deploy websites?|web deployment|static site hosting|deploy.{0,80}frontend"),
    ("Cloud Hosting Platform", "Software & Digital Products", r"cloud hosting|web hosting|managed hosting|host.{0,80}applications?|cloud infrastructure"),
    ("Database Platform", "Software & Digital Products", r"database platform|managed database|serverless database|sql database|data warehouse"),
    ("Source Code Collaboration Platform", "Software & Digital Products", r"source code|code collaboration|git repositor|version control|code hosting"),
    ("Developer Documentation Platform", "Software & Digital Products", r"developer documentation|documentation platform|api documentation|docs for developers"),
    ("Internal Tool Builder", "Software & Digital Products", r"internal tools?|admin panels?|business apps? without code|build.{0,80}back office"),
    ("No-code Automation Platform", "Software & Digital Products", r"no[- ]code automation|workflow automation|automate workflows?|connect your apps|integration automation"),
    ("Localization Management Software", "Software & Digital Products", r"localization|translation management|translate.{0,80}product|multilingual content"),
    ("Developer Tools", "Software & Digital Products", r"developer tools?|tools for developers?|developer platform|software developers?"),
    ("Customer Support Automation", "Business & Professional Services", r"support automation|automate.{0,80}support|ai customer service|customer service automation"),
    ("Customer Support Software", "Business & Professional Services", r"customer support|help desk|helpdesk|support tickets?|customer service software"),
    ("Live Chat Software", "Business & Professional Services", r"live chat|website chat|chat with customers?|conversational support"),
    ("Customer Messaging Platform", "Advertising, Branding & Media", r"customer messaging|business messaging|messaging platform|communicate with customers?"),
    ("Knowledge Base Software", "Business & Professional Services", r"knowledge base|help center|self[- ]service support|documentation for customers"),
    ("Project Management Software", "Business & Professional Services", r"project management|manage projects?|project planning|project collaboration"),
    ("Task Management Software", "Business & Professional Services", r"task management|to[- ]do list|manage tasks?|task tracking"),
    ("Team Collaboration Platform", "Business & Professional Services", r"team collaboration|collaboration platform|work together|team workspace"),
    ("Knowledge Management Software", "Business & Professional Services", r"knowledge management|team knowledge|company wiki|workplace knowledge"),
    ("Document Collaboration Software", "Business & Professional Services", r"document collaboration|collaborative documents?|document workspace|edit.{0,80}documents? together"),
    ("Note-taking Software", "Business & Professional Services", r"note[- ]taking|take notes?|notes app|organize.{0,80}notes"),
    ("Virtual Office Software", "Business & Professional Services", r"virtual office|remote office|distributed teams?.{0,80}office|office in the cloud"),
    ("Video Conferencing Software", "Business & Professional Services", r"video conferencing|video meetings?|online meetings?|video calls?"),
    ("Automated Time Tracking Software", "Business & Professional Services", r"automatic time tracking|automated time tracking|track.{0,80}time automatically"),
    ("Time Tracking Software", "Business & Professional Services", r"time tracking|timesheet|track billable|employee time"),
    ("Employee Performance Management Software", "Business & Professional Services", r"performance management|employee performance|performance reviews?|objectives and key results|\bokr\b"),
    ("Employee Engagement Software", "Business & Professional Services", r"employee engagement|employee experience|team engagement|workplace culture"),
    ("HR Management Software", "Business & Professional Services", r"hr software|human resources?|people operations|employee management|\bhris\b"),
    ("Recruitment Software", "Careers & Employment", r"recruiting software|applicant tracking|\bats\b|talent acquisition|hire.{0,80}candidates?"),
    ("Talent Marketplace", "Careers & Employment", r"talent marketplace|hire freelancers?|find talent|freelance talent"),
    ("Job Marketplace", "Careers & Employment", r"job board|find jobs?|job marketplace|career opportunities|remote jobs?"),
    ("Professional Networking Platform", "Careers & Employment", r"professional network|career network|network.{0,80}professionals?|connect.{0,80}professionals?"),
    ("Payroll Software", "Finance & Insurance", r"payroll|pay employees?|salary payments?"),
    ("Employee Benefits Platform", "Finance & Insurance", r"employee benefits|benefits platform|health benefits|workplace benefits"),
    ("Expense Management Software", "Finance & Insurance", r"expense management|expense reports?|corporate cards?|reimburse.{0,80}team|company spend"),
    ("Accounting Software", "Finance & Insurance", r"accounting software|bookkeeping|financial accounting|invoicing and accounting"),
    ("Invoicing Software", "Finance & Insurance", r"invoice software|online invoicing|create.{0,80}invoices?|billing invoices?"),
    ("Subscription Billing Software", "Finance & Insurance", r"subscription billing|recurring billing|billing platform|manage subscriptions?"),
    ("Financial Planning Software", "Finance & Insurance", r"financial planning|cash flow forecast|financial model|budgeting software"),
    ("Business Planning Software", "Business & Professional Services", r"business planning|business plan|startup planning|plan your business"),
    ("Tax Preparation Software", "Finance & Insurance", r"tax software|file your taxes?|tax preparation|tax filing"),
    ("Banking Platform", "Finance & Insurance", r"online banking|business banking|digital bank|bank account|banking platform"),
    ("Lending Platform", "Finance & Insurance", r"business loans?|personal loans?|lending platform|borrow money|credit platform"),
    ("Investment Platform", "Finance & Insurance", r"investment platform|investing app|wealth management|manage.{0,80}investments?|stock trading"),
    ("Financial Data Platform", "Finance & Insurance", r"financial data|market data|banking data|connect.{0,80}bank accounts?|financial api"),
    ("Cryptocurrency Platform", "Finance & Insurance", r"cryptocurrency|crypto exchange|buy.{0,80}bitcoin|blockchain platform|digital assets?"),
    ("E-commerce Platform", "Retail & Consumer Goods", r"e[- ]commerce platform|online store builder|sell online|commerce platform"),
    ("Online Marketplace", "Retail & Consumer Goods", r"online marketplace|buy and sell|marketplace for"),
    ("Retail Shopping Service", "Retail & Consumer Goods", r"shop online|online shop|online store|fashion store|shopping experience"),
    ("Food Delivery Service", "Food & Beverage", r"food delivery|order food|restaurant delivery|meal delivery"),
    ("Restaurant Ordering Platform", "Food & Beverage", r"restaurant ordering|online ordering for restaurants?|digital menu|order ahead"),
    ("Travel Booking Platform", "Travel & Tourism", r"travel booking|book flights?|book hotels?|trip planning|travel platform"),
    ("Property Management Software", "Housing & Real Estate", r"property management|manage.{0,80}properties|landlord software|rental management"),
    ("Real Estate Marketplace", "Housing & Real Estate", r"real estate marketplace|homes? for sale|find (?:a |your )?home|buy.{0,80}property|property listings?"),
    ("Freelance Marketplace", "Careers & Employment", r"freelance marketplace|freelancers?.{0,80}clients?|find freelance work|hire.{0,80}freelancers?"),
    ("Inventory Management Software", "Business & Professional Services", r"inventory management|stock management|warehouse management|track.{0,80}inventory"),
    ("Logistics Management Software", "Business & Professional Services", r"logistics platform|shipping software|delivery management|supply chain|freight"),
    ("Proposal & Contract Software", "Business & Professional Services", r"proposal software|contracts? online|e[- ]signature|electronic signature|create.{0,80}proposals?"),
    ("Legal Services", "Business & Professional Services", r"legal services?|law firm|legal advice|attorneys?|lawyers?"),
    ("Recruiting Services", "Careers & Employment", r"recruiting agency|recruitment services?|talent search|executive search"),
    ("Accounting Services", "Finance & Insurance", r"accounting services?|bookkeeping services?|accountants? for"),
    ("Management Consulting Services", "Business & Professional Services", r"management consulting|business consulting|strategy consulting|consulting firm|consultants? help"),
    ("Software Development Services", "Business & Professional Services", r"software development (?:agency|services?|company)|web development agency|app development|engineering consultancy"),
    ("Product Design Services", "Advertising, Branding & Media", r"product design (?:agency|studio|services?)|ux agency|ui/ux (?:agency|studio)|design consultancy"),
    ("Brand Strategy Services", "Advertising, Branding & Media", r"branding agency|brand strategy|brand identity|creative branding"),
    ("Digital Marketing Services", "Advertising, Branding & Media", r"digital marketing agency|marketing services?|growth agency|seo agency|advertising agency"),
)

TAG_FALLBACKS = (
    ({"accounting"}, "Accounting Software", "Finance & Insurance"),
    ({"crypto"}, "Cryptocurrency Platform", "Finance & Insurance"),
    ({"fintech", "finance"}, "Financial Management Software", "Finance & Insurance"),
    ({"crm"}, "CRM Software", "Business & Professional Services"),
    ({"mail", "email", "mailchimp"}, "Email Marketing Software", "Advertising, Branding & Media"),
    ({"social-media", "social media"}, "Social Media Management Software", "Advertising, Branding & Media"),
    ({"marketing"}, "Marketing Automation Software", "Advertising, Branding & Media"),
    ({"design-tools", "design tools", "figma"}, "Design & Prototyping Software", "Software & Digital Products"),
    ({"artificial-intelligence"}, "AI Productivity Software", "Software & Digital Products"),
    ({"course", "education", "learning"}, "Professional Learning Platform", "Education & Digital Skills"),
    ({"health", "healthcare", "medical"}, "Digital Health Platform", "Medicine & Healthcare"),
    ({"real-estate", "real estate", "property"}, "Property Search & Management Service", "Housing & Real Estate"),
    ({"store", "ecommerce", "e-commerce", "retail", "fashion"}, "Retail Shopping Service", "Retail & Consumer Goods"),
    ({"agency", "design service"}, "Creative Agency Services", "Advertising, Branding & Media"),
    ({"book", "publishing"}, "Digital Publishing Platform", "Arts, Media & Culture"),
    ({"gaming"}, "Gaming Platform", "Arts, Media & Culture"),
    ({"event"}, "Event Management Platform", "Events & Celebrations"),
    ({"wordpress"}, "WordPress Plugin", "Software & Digital Products"),
    ({"job board", "hiring"}, "Job Marketplace", "Careers & Employment"),
    ({"software", "saas", "paas"}, "Business Operations Software", "Software & Digital Products"),
    ({"corporate", "business", "freelance", "productized service"}, "Professional Business Services", "Business & Professional Services"),
    ({"mobile-app", "mobile app", "application", "product"}, "Consumer Digital Service", "Software & Digital Products"),
)

PAGE_COMPONENTS = {
    "landing-page": ["navigation", "hero_section", "feature_sections", "call_to_action", "footer"],
    "login": ["brand_mark", "login_form", "credential_fields", "primary_action", "support_links"],
    "signup": ["brand_mark", "registration_form", "account_fields", "primary_action", "trust_message"],
    "pricing": ["navigation", "pricing_cards", "plan_features", "comparison_content", "call_to_action"],
    "about": ["navigation", "introduction", "mission_content", "team_or_company_content", "footer"],
    "404": ["error_code", "error_message", "recovery_action", "supporting_visual"],
    "notfound": ["error_code", "error_message", "recovery_action", "supporting_visual"],
}


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.landingfolio.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def split_tags(value):
    return [part.strip().casefold() for part in str(value or "").split("|") if part.strip()]


def snake(value):
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().casefold()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


def humanize_slug(value):
    words = re.sub(r"[-_]+", " ", value).split()
    label = " ".join(word.upper() if word.casefold() in {"ai", "api", "crm", "nft", "saas", "ui", "ux"} else word.title() for word in words)
    return label or "Website"


def short_brand(title, slug):
    value = html.unescape(str(title or "")).strip()
    value = re.sub(r"\s+", " ", value)
    for separator in (" | ", " — ", " – "):
        first = value.split(separator, 1)[0].strip()
        if len(first) >= 2:
            value = first
            break
    if not value or norm(value) in {"landing page", "login", "signup", "pricing", "about", "404", "not found"}:
        value = humanize_slug(slug)
    words = value.split()
    if len(words) > 8:
        value = " ".join(words[:8])
    if len(value) > 58:
        value = value[:58].rsplit(" ", 1)[0].rstrip(" -|,:;")
    return value or humanize_slug(slug)


def site_host(url):
    host = (urlparse(str(url or "")).hostname or "").casefold()
    return host[4:] if host.startswith("www.") else host


def load_ocr_evidence(path, manifest_rows):
    if not path or not path.is_file():
        return {"by_group": {}, "by_host": {}}
    rows_by_basename = defaultdict(list)
    for row in manifest_rows:
        rows_by_basename[Path(row["local_path"].replace("\\", "/")).name].append(row)
    by_group = defaultdict(list)
    by_host = defaultdict(list)
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"invalid OCR JSONL line {line_number}: {exc}") from exc
            text = re.sub(r"\s+", " ", str(item.get("text") or "")).strip()
            basename = Path(str(item.get("path") or "").replace("\\", "/")).name
            matches = rows_by_basename.get(basename, [])
            if not matches:
                continue
            for row in matches:
                group = f"{row['slug']}::{row['page_type']}"
                if text and text not in by_group[group]:
                    by_group[group].append(text)
                host = site_host(row.get("original_site_url"))
                if text and text not in by_host[host]:
                    by_host[host].append(text)
    return {
        "by_group": {key: " ".join(values) for key, values in by_group.items()},
        "by_host": {key: " ".join(values) for key, values in by_host.items()},
    }


def ocr_text_for(rows, ocr_index):
    first = rows[0]
    group = f"{first['slug']}::{first['page_type']}"
    exact = ocr_index.get("by_group", {}).get(group, "")
    related = ocr_index.get("by_host", {}).get(site_host(first.get("original_site_url")), "")
    return exact or related


def normalized_tag_set(rows):
    values = set()
    for row in rows:
        values.update(split_tags(row.get("industry_keywords")))
    return values


def first_rule_value(tags, rules, fallback):
    for needles, value in rules:
        if tags & needles:
            return value
    return fallback


def subject_label(rows, ocr_text=""):
    first = rows[0]
    tags = normalized_tag_set(rows)
    evidence = " ".join((
        html.unescape(str(first.get("title") or "")),
        str(first.get("slug") or "").replace("-", " "),
        str(first.get("original_site_url") or ""),
        " ".join(sorted(tags)),
        str(ocr_text or ""),
    )).casefold()
    evidence = re.sub(r"\s+", " ", evidence)
    subject = ""
    domain = ""
    for candidate, candidate_domain, pattern in SERVICE_RULES:
        if re.search(pattern, evidence, flags=re.IGNORECASE):
            subject = candidate
            domain = candidate_domain
            break
    if not subject:
        for needles, candidate, candidate_domain in TAG_FALLBACKS:
            if tags & needles:
                subject = candidate
                domain = candidate_domain
                break
    if not subject:
        subject = "Digital Information Service"
        domain = "Technology & Digital Services"
    path = []
    if len(subject) > 100 or len(re.findall(r"[A-Za-z0-9]+", subject)) > 12:
        raise RuntimeError(f"subject is not concise enough: {subject}")
    if re.search(r"\s[—–-]\s", subject) or subject in {
        "Website", "SaaS Product", "Business Service", "Digital Product", "Software Product",
        "Design Tool", "Social Media Tool", "Email Platform", "Marketing Platform",
        "Health Platform", "Real Estate Platform", "Mobile App", "Online Store",
    }:
        raise RuntimeError(f"UI subject must be a service or functional category: {subject}")
    return subject, path, domain


def parse_hexes(rows):
    colors = []
    for row in rows:
        for value in split_tags(row.get("color_keywords")):
            if re.fullmatch(r"#[0-9a-f]{6}", value) and value not in colors:
                colors.append(value)
    return colors[:12]


def color_metrics(rows):
    colors = parse_hexes(rows)
    scores = Counter()
    saturation_total = 0.0
    brightness_total = 0.0
    monochrome_weight = 0.0
    total_weight = 0.0
    for index, value in enumerate(colors):
        red, green, blue = (int(value[offset:offset + 2], 16) for offset in (1, 3, 5))
        _, saturation, brightness = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        weight = 1.0 / (1.0 + index * 0.35)
        total_weight += weight
        saturation_total += saturation * weight
        brightness_total += brightness * weight
        bucket, confidence = palette_bucket(red, green, blue)
        if bucket:
            scores[bucket] += weight * confidence
        if saturation < 0.12:
            monochrome_weight += weight
    if not colors:
        return {"scores": {"Monochrome": 1.0}, "saturation": 0.0, "brightness": 0.8, "monochrome_fraction": 1.0}
    score_total = sum(scores.values()) or 1.0
    return {
        "scores": {key: value / score_total for key, value in scores.items()},
        "saturation": saturation_total / total_weight,
        "brightness": brightness_total / total_weight,
        "monochrome_fraction": monochrome_weight / total_weight,
    }


def choose_palettes(metrics):
    scores = metrics["scores"]
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    chromatic = [(label, score) for label, score in ranked if label != "Monochrome"]
    if not chromatic or metrics["monochrome_fraction"] >= 0.78:
        return ["Monochrome"]
    if len([item for item in chromatic if item[1] >= 0.12]) >= 4 and chromatic[0][1] < 0.36:
        return ["Multicolor"]
    earth = sum(scores.get(label, 0.0) for label in ("Brown", "Orange", "Beige", "Green"))
    if earth >= 0.70 and metrics["saturation"] < 0.45:
        return ["Earth Tone"]
    if 0.16 <= metrics["saturation"] <= 0.38 and metrics["brightness"] >= 0.72 and len(chromatic) >= 2:
        return ["Pastel", chromatic[0][0]]
    chosen = [chromatic[0][0]]
    for label, score in chromatic[1:]:
        if len(chosen) >= 3:
            break
        if score >= 0.16 and score >= chromatic[0][1] * 0.42:
            chosen.append(label)
    if len(chosen) < 3 and metrics["monochrome_fraction"] >= 0.42:
        chosen.append("Monochrome")
    return chosen


def choose_styles(page_type, tags, descriptor, metrics, palettes):
    saturation = metrics["saturation"]
    brightness = metrics["brightness"]
    dark = brightness < 0.48
    light_minimal = brightness > 0.72 and saturation < 0.28
    if page_type in {"404", "notfound"} and saturation > 0.30:
        primary = "Playful"
    elif descriptor in {"Fashion Brand", "Online Store"} and ("Gold" in palettes or dark):
        primary = "Luxury"
    elif descriptor in {"Design Tool", "Publishing Platform", "Creative Agency", "Fashion Brand"}:
        primary = "Editorial"
    elif descriptor in {"AI Software", "Crypto Platform"} and dark:
        primary = "Futuristic"
    elif page_type in {"login", "signup", "pricing"} and light_minimal:
        primary = "Minimal"
    elif tags & {"corporate", "accounting", "fintech"} and saturation < 0.25:
        primary = "Corporate"
    elif light_minimal:
        primary = "Minimal"
    else:
        primary = "Modern"
    secondary = ""
    if primary != "Modern" and not (primary == "Minimal" and page_type in {"login", "signup"}):
        secondary = "Modern"
    return [primary, secondary] if secondary else [primary]


def detailed_style_tags(styles, metrics):
    tags = ["ui_design"]
    mapping = {
        "Minimal": "minimal",
        "Editorial": "editorial",
        "Playful": "playful",
        "Futuristic": "futuristic",
        "Luxury": "luxurious_palette",
        "Corporate": "corporate",
    }
    tags.extend(mapping[style] for style in styles if style in mapping)
    tags.append("dark_background" if metrics["brightness"] < 0.48 else "light_background")
    if metrics["saturation"] > 0.42:
        tags.append("vibrant_palette")
    return list(dict.fromkeys(tags))


def structure_for(page_type, responsive):
    if page_type == "landing-page":
        forms = ["hero_layout", "long_form_page", "modular_sections"]
    elif page_type in {"login", "signup"}:
        forms = ["form_centered_layout", "focused_task_layout"]
    elif page_type == "pricing":
        forms = ["pricing_cards", "comparison_layout"]
    elif page_type == "about":
        forms = ["editorial_sections", "company_profile_layout"]
    else:
        forms = ["error_state_layout", "centered_composition"]
    if responsive:
        forms.append("responsive_layout")
    return {
        "forms": forms,
        "direction": "top_to_bottom",
        "panels": "responsive_page_pair" if responsive else "single_viewport",
        "components": PAGE_COMPONENTS[page_type],
    }


def keyword_tags(rows, page_type, descriptor):
    result = ["web_ui", "responsive_web_design", PAGE_PURPOSES[page_type][1], snake(descriptor)]
    for value in split_tags(rows[0].get("industry_keywords")):
        if value in GENERIC_INDUSTRY_TAGS:
            continue
        tag = INDUSTRY_TAG_ALIASES.get(value, snake(value))
        if tag and re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", tag):
            result.append(tag)
        if len(dict.fromkeys(result)) >= 8:
            break
    return list(dict.fromkeys(result))[:8]


def build_record(rows, dimensions, ocr_text=""):
    first = rows[0]
    page_type = first["page_type"]
    purpose, subtype = PAGE_PURPOSES[page_type]
    tags = normalized_tag_set(rows)
    subject, subject_path, subject_domain = subject_label(rows, ocr_text)
    domain = subject_domain or first_rule_value(tags, DOMAIN_RULES, "Technology & Digital Services")
    descriptor = subject
    metrics = color_metrics(rows)
    palettes = choose_palettes(metrics)
    styles = choose_styles(page_type, tags, descriptor, metrics, palettes)
    devices = [row["device"] for row in rows]
    source_keywords = [tag for tag in split_tags(first.get("industry_keywords")) if tag not in GENERIC_INDUSTRY_TAGS]
    keyword_note = ", ".join(source_keywords[:8]) or "website"
    variant_note = "desktop and mobile responsive variants" if len(rows) > 1 else f"a {devices[0]} viewport variant"
    source_name = re.sub(r"\s+", " ", html.unescape(str(first.get("title") or ""))).strip()
    content = (
        f"A responsive web UI for {purpose.lower()}, preserved as {variant_note}. "
        f"The source site is “{source_name}”; the interface provides {subject.lower()}. "
        f"Source industry keywords: {keyword_note}. Original site: {first['original_site_url']}"
    )
    record = {
        "type": "Web UI",
        "scenario": "Product Design & User Experience",
        "purpose": purpose,
        "domain": domain,
        "subject": subject,
        "domain_path": [],
        "subject_path": subject_path,
        "visual_styles": styles,
        "color_palettes": palettes,
        "subtype": subtype,
        "secondary_purposes": [],
        "content_keywords": keyword_tags(rows, page_type, descriptor),
        "content": content,
        "structure": structure_for(page_type, len(rows) > 1),
        "style": detailed_style_tags(styles, metrics),
        "vocabulary_decisions": [],
    }
    validate_record({**record, "vocabulary_decisions": []})
    return record, metrics


def hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(4 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def analyze_group(item):
    source_root, source_key, rows = item
    images = []
    dimensions = {}
    ordered_hashes = []
    order = {"desktop": 0, "mobile": 1}
    for row in sorted(rows, key=lambda value: (order.get(value["device"], 9), value["local_path"])):
        path = checked_child(source_root, row["local_path"].replace("\\", "/"))
        if not path.is_file():
            raise RuntimeError(f"missing source image: {path}")
        expected_size = int(row["bytes"])
        if path.stat().st_size != expected_size:
            raise RuntimeError(f"size mismatch: {path}")
        actual_hash = hash_file(path)
        if actual_hash != row["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch: {path}")
        with Image.open(path) as image:
            width, height = image.size
            if width <= 0 or height <= 0:
                raise RuntimeError(f"invalid image dimensions: {path}")
            dimensions[row["device"]] = {"width": width, "height": height}
        virtual_name = f"{row['device']}{path.suffix.casefold()}"
        images.append((virtual_name, path))
        ordered_hashes.append(actual_hash)
    return {
        "source_key": source_key,
        "rows": rows,
        "images": images,
        "dimensions": dimensions,
        "digest": asset_digest_from_hashes(ordered_hashes),
    }


def safe_analyze(item):
    try:
        return {"result": analyze_group(item)}
    except BaseException as exc:
        return {"error": str(exc), "source_key": item[1]}


def load_groups(source_root, manifest_path):
    with manifest_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    required = {
        "collection", "title", "slug", "page_type", "device", "industry_keywords",
        "color_keywords", "original_site_url", "local_path", "bytes", "sha256",
    }
    if not rows or not required.issubset(rows[0]):
        raise RuntimeError("Landingfolio download manifest is empty or missing required columns")
    verification_path = source_root / "images" / "verification_summary.json"
    verification = load_json(verification_path)
    if (
        verification.get("verified_files") != len(rows)
        or verification.get("missing_files") != 0
        or verification.get("invalid_files") != 0
    ):
        raise RuntimeError("source verification summary does not cover every manifest row")
    grouped = defaultdict(list)
    for row in rows:
        if row["page_type"] not in PAGE_PURPOSES:
            raise RuntimeError(f"unsupported page type: {row['page_type']}")
        grouped[f"{row['slug']}::{row['page_type']}"].append(row)
    groups = []
    for source_key, values in sorted(grouped.items()):
        devices = [value["device"] for value in values]
        if len(devices) != len(set(devices)) or any(device not in {"desktop", "mobile"} for device in devices):
            raise RuntimeError(f"invalid responsive variants for {source_key}: {devices}")
        groups.append((source_root, source_key, values))
    return rows, groups, verification


def scan_library(library, catalog):
    catalog_paths = catalog_templates(catalog)
    digest_to_path = {}
    metadata_by_path = {}
    leaf_counts = Counter()
    repairs = 0
    for metadata_path in sorted(metadata_files(library)):
        metadata = load_json(metadata_path)
        skill_path = metadata_path.parent.relative_to(library).as_posix()
        metadata_by_path[skill_path] = metadata
        digest = existing_hash(library, skill_path, metadata)
        if digest:
            digest_to_path.setdefault(digest, skill_path)
        key = (
            metadata["type"], metadata["scenario"], metadata["purpose"], metadata["domain"],
            metadata["subject"], metadata["visual_styles"][0], metadata["color_palettes"][0],
        )
        leaf_counts[key] += 1
        if template_key(skill_path) not in catalog_paths:
            ensure_catalog_path(catalog, metadata, skill_path)
            catalog_paths[template_key(skill_path)] = skill_path
            repairs += 1
    return catalog_paths, digest_to_path, metadata_by_path, leaf_counts, repairs


def leaf_key(record):
    return (
        record["type"], record["scenario"], record["purpose"], record["domain"],
        record["subject"], record["visual_styles"][0], record["color_palettes"][0],
    )


def analyze_selected(groups, workers):
    results = []
    failures = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for index, analysis in enumerate(executor.map(safe_analyze, groups), 1):
            if "error" in analysis:
                failures.append({"source_key": analysis["source_key"], "error": analysis["error"]})
            else:
                results.append(analysis["result"])
            if index % 100 == 0:
                print(
                    json.dumps({"analyzed": index, "total": len(groups), "failures": len(failures)}),
                    file=sys.stderr,
                    flush=True,
                )
    return results, failures


def prepare_records(results, catalog, digest_to_path, leaf_counts, ocr_index):
    vocab = VocabularyManager(catalog["_meta"])
    planned_digests = {}
    prepared = []
    duplicates = []
    for result in results:
        digest = result["digest"]
        existing = digest_to_path.get(digest) or planned_digests.get(digest)
        if existing:
            duplicates.append({**result, "skill_path": existing})
            continue
        record, color_evidence = build_record(
            result["rows"], result["dimensions"], ocr_text_for(result["rows"], ocr_index),
        )
        record = vocab.canonicalize(record)
        key = leaf_key(record)
        leaf_counts[key] += 1
        skill_path = f"items/web-ui/tpl-{digest[:20]}"
        planned_digests[digest] = skill_path
        prepared.append({**result, "record": record, "color_evidence": color_evidence, "skill_path": skill_path})
    over_limit = sorted(
        ({"count": count, "leaf": list(key)} for key, count in leaf_counts.items() if count > 10),
        key=lambda item: (-item["count"], item["leaf"]),
    )
    return vocab, prepared, duplicates, over_limit, max(leaf_counts.values(), default=0)


def summarize(mode, rows, groups, results, failures, prepared, duplicates, over_limit, max_leaf_size, repairs, verification):
    records = [item["record"] for item in prepared]
    return {
        "mode": mode,
        "source_images": len(rows),
        "verified_source_images": verification.get("verified_files"),
        "template_groups": len(groups),
        "responsive_pairs": sum(len(group[2]) == 2 for group in groups),
        "single_viewport_groups": sum(len(group[2]) == 1 for group in groups),
        "reference_assets_inspected": sum(len(item["images"]) for item in results),
        "new_templates": len(prepared),
        "duplicate_templates": len(duplicates),
        "analysis_failures": len(failures),
        "catalog_repairs": repairs,
        "maximum_leaf_size": max_leaf_size,
        "over_limit_leaf_count": len(over_limit),
        "counts": {
            "purpose": dict(Counter(record["purpose"] for record in records)),
            "domain": dict(Counter(record["domain"] for record in records)),
            "visual_style": dict(Counter(record["visual_styles"][0] for record in records)),
            "color_palette": dict(Counter(record["color_palettes"][0] for record in records)),
        },
        "failures": failures[:30],
        "over_limit_examples": over_limit[:30],
        "samples": [
            {
                "source_key": item["source_key"],
                "assets": [str(path) for _, path in item["images"]],
                "record": {
                    key: value for key, value in item["record"].items()
                    if key != "vocabulary_decisions"
                },
                "color_evidence": item["color_evidence"],
            }
            for item in prepared[:30]
        ],
    }


def checkpoint(catalog_path, state_path, catalog, vocab, summary, complete=False):
    vocab.sort()
    if complete:
        for key, value in catalog.items():
            if key != "_meta":
                sort_catalog_tree(value)
    write_json_atomic(catalog_path, catalog)
    write_json_atomic(state_path, {**summary, "updated_at": datetime.now().isoformat(timespec="seconds"), "complete": complete})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--ocr-evidence", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=min(6, max(os.cpu_count() or 2, 2)))
    parser.add_argument("--checkpoint-every", type=int, default=250)
    args = parser.parse_args()

    library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args, library)
    with archive_lock(library):
        return run(args, library)


def run(args, library):
    source_root = args.source.expanduser().resolve()
    manifest_path = (args.manifest or source_root / "images" / "download_manifest.csv").resolve()
    catalog_path = checked_child(library, "catalog.json")
    catalog = load_json(catalog_path)
    if catalog.get("_meta", {}).get("schema_version") != "5.0":
        raise SystemExit("ERROR: target catalog must use schema 5.0")

    rows, groups, verification = load_groups(source_root, manifest_path)
    default_ocr_path = library / ".bulk-archive" / "landingfolio" / "ocr-evidence.jsonl"
    ocr_path = (args.ocr_evidence or default_ocr_path).resolve()
    ocr_index = load_ocr_evidence(ocr_path, rows)
    if args.limit is not None:
        groups = groups[:max(args.limit, 0)]
        selected_keys = {item[1] for item in groups}
        rows = [row for row in rows if f"{row['slug']}::{row['page_type']}" in selected_keys]

    catalog_paths, digest_to_path, metadata_by_path, leaf_counts, repairs = scan_library(library, catalog)
    state_dir = library / ".bulk-archive" / "landingfolio"
    report_path = state_dir / "report.jsonl"
    candidates_path = state_dir / "candidate-records.jsonl"
    state_path = state_dir / "state.json"
    previous = load_report(report_path)

    selected = groups
    resumed = []
    if args.apply and previous:
        selected = []
        for item in groups:
            prior = previous.get(item[1])
            skill_path = prior.get("skill_path") if prior else None
            if prior and prior.get("status") in {"created", "duplicate", "repaired"} and isinstance(skill_path, str) and template_directory(library, skill_path).is_dir():
                resumed.append({"source_key": item[1], "skill_path": skill_path})
            else:
                selected.append(item)

    results, failures = analyze_selected(selected, max(args.workers, 1))
    vocab, prepared, duplicates, over_limit, max_leaf_size = prepare_records(
        results, catalog, digest_to_path, leaf_counts, ocr_index,
    )
    for item in prepared:
        key = template_key(item["skill_path"])
        if key in catalog_paths:
            raise ValueError(f"Verify the existing template ID {key} at {catalog_paths[key]}.")
        catalog_paths[key] = item["skill_path"]
    summary = summarize(
        "apply" if args.apply else "dry-run", rows, groups, results, failures,
        prepared, duplicates, over_limit, max_leaf_size, repairs, verification,
    )
    summary["resumed_skips"] = len(resumed)
    summary["ocr_evidence_path"] = str(ocr_path) if ocr_path.is_file() else None
    summary["ocr_site_count"] = len(ocr_index.get("by_host", {}))

    if not args.apply:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if failures or over_limit:
            raise SystemExit("ERROR: dry-run found failures or over-capacity leaves")
        return

    if failures:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        raise SystemExit("ERROR: source inspection failures must be resolved before applying")
    if over_limit:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        raise SystemExit("ERROR: refine real Subject distinctions before applying")

    state_dir.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if not report_path.exists():
        backup_dir = library / ".taxonomy-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = backup_dir / f"landingfolio-{stamp}-catalog.json"
        shutil.copy2(catalog_path, backup_path)
    summary["backup"] = str(backup_path) if backup_path else None

    work = sorted(
        [("duplicate", item) for item in duplicates] + [("create", item) for item in prepared],
        key=lambda pair: pair[1]["source_key"],
    )
    created = 0
    duplicate_count = 0
    with report_path.open("a", encoding="utf-8") as report_handle, candidates_path.open("a", encoding="utf-8") as candidate_handle:
        for index, (action, item) in enumerate(work, 1):
            if action == "duplicate":
                skill_path = item["skill_path"]
                duplicate_count += 1
                status = "duplicate"
            else:
                append_jsonl(candidate_handle, {
                    "source_key": item["source_key"],
                    "assets": [path.relative_to(source_root).as_posix() for _, path in item["images"]],
                    "dimensions": item["dimensions"],
                    "source_page_url": item["rows"][0].get("landingfolio_page_url"),
                    "original_site_url": item["rows"][0].get("original_site_url"),
                    "record": item["record"],
                })
                skill_path, metadata, was_created = create_item(
                    library, item["record"], item["images"], item["digest"],
                )
                ensure_catalog_path(catalog, metadata, skill_path)
                digest_to_path[item["digest"]] = skill_path
                metadata_by_path[skill_path] = metadata
                status = "created" if was_created else "repaired"
                created += int(was_created)
            append_jsonl(report_handle, {
                "source_key": item["source_key"],
                "status": status,
                "skill_path": skill_path,
                "digest": item["digest"],
                "reference_asset_count": len(item["images"]),
            })
            if index % 100 == 0:
                print(json.dumps({
                    "progress": index,
                    "pending": len(work),
                    "created": created,
                    "duplicates": duplicate_count,
                }), file=sys.stderr, flush=True)
            if index % max(args.checkpoint_every, 1) == 0:
                checkpoint(catalog_path, state_path, catalog, vocab, {
                    **summary, "created": created, "duplicates_written": duplicate_count,
                })

    summary.update({
        "created": created,
        "duplicates_written": duplicate_count,
        "catalog_schema": catalog["_meta"]["schema_version"],
    })
    checkpoint(catalog_path, state_path, catalog, vocab, summary, complete=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()
