"""Skill-based keyword matching: no scores, no ranking.

An adviser is recommended when at least ONE of their ticked skill areas matches
one of the keywords the student typed. The title is NOT used for matching.
Keywords are separated by commas, and are shown back exactly as typed.

To teach the system a new word, add it to that area in AREAS (lowercase).
It only knows the words written in this file.
"""
import json
import re
import unicodedata

# Skill area -> words that point to it. Each line is:
#   ("words separated by commas", "why those words belong to this skill")
# The reason is shown to students on the "Why recommended?" page.
# "words" count anywhere in a keyword. "alone" count only when they are the whole
# keyword, because inside a phrase they can mean something else ("food security").
AREAS = {
    "Web Development": {
        "words": [
            ("web development, web, web system, website, web app, web application, web based",
             "It refers to a website or a system used through a web browser, and building these is Web Development."),
            ("online system, online portal, e-commerce",
             "Online systems, portals and online stores are usually built as websites or web applications."),
            ("html, html5, css, css3",
             "HTML and CSS are used to structure and style web pages."),
            ("javascript",
             "JavaScript is a programming language widely used to make web pages interactive."),
            ("node.js, nodejs",
             "Node.js runs JavaScript on a server, often for the back end of a web application."),
            ("php, laravel",
             "PHP, including its Laravel framework, is commonly used to build the server side of websites."),
            ("reactjs, react.js, react js, vue, vuejs, vue.js",
             "React and Vue are used to build web user interfaces."),
            ("rest api, restful, web api, api integration",
             "Web APIs let websites, apps and servers exchange data."),
            ("ui/ux, ux design, ui design, user interface, user experience",
             "This is about designing screens and how people use them. In this system, UI/UX is grouped under Web Development."),
        ],
        "alone": [
            ("react",
             "React is used to build web user interfaces."),
            ("rest, api",
             "REST APIs are a common way for web applications to exchange data."),
        ],
    },
    "Cybersecurity": {
        "words": [
            ("cybersecurity, cyber security, secure, system security, information security, data security",
             "It is about protecting systems or information from unauthorized access and attacks."),
            ("database security",
             "It is about protecting stored data, which is a security task."),
            ("network security",
             "It is about protecting a network and the data that travels through it."),
            ("intrusion detection, intrusion prevention",
             "These detect or block unauthorized activity on a system or network."),
            ("ethical hacking, penetration testing, pentest, vulnerability assessment",
             "These are authorized ways of finding security weaknesses so they can be fixed."),
            ("cryptography, cryptographic, encryption, encrypted, decryption",
             "Cryptography protects information, for example by encrypting it so only permitted people can read it."),
            ("hashing",
             "Hashing is used to protect stored passwords and to check whether data has changed."),
            ("blockchain",
             "Blockchain uses cryptography to link records so that tampering can be detected. In this system it is grouped under Cybersecurity."),
            ("incident response, digital forensics",
             "These deal with handling security incidents and investigating digital evidence."),
            ("siem, security information and event management, splunk, wazuh",
             "These tools or methods collect and review system activity to help detect security threats."),
            ("authentication, password, otp",
             "These help confirm who a user is before giving access."),
            ("data privacy, data protection",
             "It is about keeping people's information protected."),
        ],
        "alone": [
            ("security, privacy",
             "It is about protecting systems or people's information."),
        ],
    },
    "Database Systems": {
        "words": [
            ("database systems, database, database design, relational schema, database normalization",
             "It is about how a system's data is organized, stored and retrieved in a database."),
            ("mysql, mariadb, postgresql, postgres",
             "This is software for storing and managing data in relational databases."),
            ("mongodb, mongo db, nosql",
             "This refers to NoSQL databases, such as MongoDB, which store data without a traditional table design."),
            ("sql, sql query, sql queries",
             "SQL is the language used to work with data in relational databases."),
            ("data storage, record management, records management",
             "Storing and managing records usually depends on a database."),
        ],
        "alone": [
        ],
    },
    "Networking": {
        "words": [
            ("networking, computer network",
             "It is about connecting devices so they can communicate."),
            ("tcp/ip, tcp, ip addressing, subnetting",
             "These cover how devices are addressed and how data moves across a network."),
            ("cisco, routing protocol, network routing, router",
             "These relate to routing data between networks, including with network equipment such as Cisco devices."),
            ("vpn, virtual private network",
             "A VPN creates a protected connection across another network."),
            ("firewall",
             "A firewall controls which traffic can enter or leave a network or device."),
            ("lan, wan, local area network, wide area network, wifi, wi-fi",
             "These are types of networks or network connections."),
            ("network admin, network administration, network management, network monitoring",
             "These are about setting up, managing and watching over a network."),
        ],
        "alone": [
            ("network",
             "It refers to a computer network, which belongs to Networking."),
        ],
    },
    "Software Engineering": {
        "words": [
            ("software engineering, software development",
             "It is about planning, building and maintaining software in an organized way."),
            ("oop, object oriented",
             "Object-oriented programming is a way of organizing software code around objects."),
            ("design pattern, mvc",
             "Design patterns such as MVC are reusable ways of structuring software."),
            ("git, github, gitlab, version control",
             "These track changes to code and help developers work together."),
            ("agile, scrum, kanban",
             "These are ways of planning and managing software development work."),
            ("software testing, quality assurance, qa testing, unit testing, test automation",
             "Testing and quality assurance check that software works as intended."),
            ("ci/cd, continuous integration, continuous deployment, continuous delivery",
             "CI/CD automates steps for checking and releasing software changes."),
        ],
        "alone": [
            ("testing",
             "In this system, testing means software testing."),
        ],
    },
    "Data Analytics": {
        "words": [
            ("data analytics, data analysis, analytics, data science, data mining",
             "It is about examining data to find patterns and useful information."),
            ("predictive analytics, forecasting",
             "These use existing data to estimate what may happen next."),
            ("data visualization, data visualisation, power bi, tableau, dashboard",
             "These present data in charts or dashboards so it is easier to understand."),
            ("python, pandas",
             "Python and its pandas library are widely used to process and analyze data. In this system they are grouped under Data Analytics."),
            ("r language, r programming, rstudio",
             "R is a language used for statistics and data analysis, and RStudio is a tool for working with it."),
            ("microsoft excel, ms excel, spreadsheet, google sheets",
             "Spreadsheets are used to organize, calculate and analyze data."),
        ],
        "alone": [
            ("r",
             "R is a language used for statistics and data analysis."),
            ("excel",
             "Excel is a spreadsheet program used to organize and analyze data."),
        ],
    },
    "Systems Analysis": {
        "words": [
            ("systems analysis, system analysis, system design",
             "It is about studying what a system needs and planning how it should work."),
            ("requirements gathering, requirements analysis, requirements elicitation",
             "These identify and study what users need from a system."),
            ("use case, use case diagram, use case modeling",
             "Use cases describe how users interact with a system."),
            ("er diagram, erd, entity relationship",
             "Entity relationship diagrams show the data in a system and how it is connected."),
            ("dfd, data flow diagram",
             "Data flow diagrams show how information moves through a system."),
            ("feasibility study, feasibility analysis",
             "A feasibility study checks whether a proposed system is practical to build and use."),
        ],
        "alone": [
        ],
    },
    "Cloud Computing": {
        "words": [
            ("cloud computing, cloud based, cloud storage",
             "It uses computing or storage services provided over the internet."),
            ("aws, amazon web services, azure",
             "AWS and Azure are cloud service platforms."),
            ("docker, containerization, containerized",
             "Containers package software so it can run consistently. In this system they are grouped under Cloud Computing."),
            ("kubernetes, k8s",
             "Kubernetes manages containerized applications and is widely used in cloud deployments."),
            ("serverless, cloud functions, aws lambda",
             "Serverless services run code without the developer managing the servers."),
            ("devops",
             "DevOps joins software development and operations. In this system it is grouped under Cloud Computing."),
        ],
        "alone": [
            ("cloud",
             "It refers to cloud services, which belong to Cloud Computing."),
        ],
    },
    "Mobile Development": {
        "words": [
            ("mobile development, mobile app, mobile application, mobile based, mobile, smartphone",
             "It refers to software or a system used on phones or similar mobile devices, and building it is Mobile Development."),
            ("mobile ui, mobile user interface",
             "This is about designing the screens of a mobile app."),
            ("android",
             "Android is an operating system for mobile devices, and apps made for it are mobile apps."),
            ("ios, iphone",
             "iOS is the operating system of the iPhone, so this involves apps for mobile devices."),
            ("swiftui, swift programming",
             "Swift and SwiftUI are commonly used to build apps for Apple devices such as the iPhone."),
            ("react native, flutter",
             "React Native and Flutter are frameworks used to build mobile apps."),
        ],
        "alone": [
            ("swift",
             "Swift is a programming language commonly used to build iPhone apps."),
            ("app",
             "In this system, an app means a mobile application."),
        ],
    },
    "Internet of Things (IoT)": {
        "words": [
            ("internet of things, iot, iot protocol",
             "The Internet of Things connects physical devices so they can collect and share data."),
            ("arduino, raspberry pi, esp32, esp8266, nodemcu",
             "These are small boards or chips often used to build IoT devices."),
            ("sensor, actuator",
             "Sensors collect readings and actuators perform physical actions in IoT devices."),
            ("mqtt, coap, lora, lorawan, zigbee",
             "These are communication technologies used to connect IoT devices."),
            ("embedded system, embedded programming, microcontroller, firmware",
             "These involve computers and code built into devices, which IoT hardware relies on."),
            ("smart home, smart farming, smart agriculture",
             "These projects commonly use connected sensors and devices."),
            ("rfid",
             "RFID reads tags wirelessly. In this system it is grouped under IoT."),
        ],
        "alone": [
        ],
    },
    "Machine Learning": {
        "words": [
            ("machine learning",
             "Machine learning builds programs that learn patterns from data."),
            ("deep learning",
             "Deep learning is a kind of machine learning that uses layered neural networks."),
            ("predictive model",
             "A predictive model estimates results from data and is often built with machine learning."),
            ("image recognition",
             "Image recognition identifies what is in a picture and is commonly done with machine learning."),
            ("artificial intelligence",
             "Artificial intelligence is broader than machine learning. In this system, AI projects are grouped under Machine Learning."),
            ("chatbot, natural language processing",
             "These work with human language and may use machine learning. In this system they are grouped under Machine Learning."),
        ],
        "alone": [
            ("ai",
             "AI is broader than machine learning. In this system, AI projects are grouped under Machine Learning."),
        ],
    },
}

SKILL_ORDER = list(AREAS)


def _explain(groups):
    """Turns the lines above into {word: reason}."""
    return {word: why for words, why in groups for word in words.split(", ")}


def _pattern(term):
    # Whole words only. A space also matches a hyphen, and a final "s" is allowed.
    body = r"[\s\-]+".join(re.escape(part) for part in term.split())
    plural = "s?" if len(term) > 3 else ""
    return re.compile(rf"(?<![A-Za-z0-9]){body}{plural}(?![A-Za-z0-9])", re.IGNORECASE)


_WORDS = {area: _explain(info["words"]) for area, info in AREAS.items()}
_ALONE = {area: _explain(info["alone"]) for area, info in AREAS.items()}
_PATTERNS = {
    area: [(word, _pattern(word)) for word in sorted(words, key=len, reverse=True)]
    for area, words in _WORDS.items()
}


def split_keywords(keywords):
    """The student's keywords, as typed, without blanks or repeats."""
    tags = {}
    for tag in re.split(r"[,;\n]+", keywords):
        tag = " ".join(tag.split())
        if tag:
            tags.setdefault(tag.lower(), tag)
    return list(tags.values())


def find_areas(tag):
    """The categories (skill areas) of one keyword: {area: why it belongs there}."""
    areas = {}
    for area in AREAS:
        if tag.lower() in _ALONE[area]:
            areas[area] = _ALONE[area][tag.lower()]
            continue
        for word, pattern in _PATTERNS[area]:  # longest, most specific word first
            match = pattern.search(tag)
            if not match:
                continue
            why = _WORDS[area][word]
            if match.group(0).lower() != tag.lower():
                why = f'Your keyword contains "{match.group(0)}". {why}'
            areas[area] = why
            break
        if area not in areas and tag.lower() == area.lower():
            areas[area] = "This keyword is the name of the skill itself."
    return areas


def read_skills(stored):
    """Reads an adviser's ticked areas. Older saved data counts as nothing ticked."""
    try:
        data = json.loads(stored or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [skill for skill in SKILL_ORDER if skill in data]


# ─── SORTING BY SURNAME ───────────────────────────────────────────
TITLES = {"prof", "professor", "dr", "mr", "mrs", "ms", "engr", "atty", "sir", "maam"}
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "edd", "dit", "mit", "msit", "mscs", "lpt"}
SURNAME_PREFIXES = {"de", "del", "dela", "delos", "delas", "la", "las", "los",
                    "san", "santa", "santo", "sta", "sto", "da", "van", "von"}


def _plain(text):
    """Lowercase letters and digits only, so 'Nuñez' sorts like 'Nunez'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if ch.isalnum())


def surname_key(full_name):
    """Sort key: (surname, first names). 'Prof. Juan Dela Cruz Jr.' -> ('delacruz', 'juan')."""
    words = [w for w in full_name.replace(",", " ").split() if _plain(w)]
    while len(words) > 1 and _plain(words[0]) in TITLES:
        words.pop(0)
    while len(words) > 1 and _plain(words[-1]) in SUFFIXES:
        words.pop()
    if not words:
        return ("", "")
    start = len(words) - 1
    # Keep "Dela Cruz" or "San Jose" together, but always leave a first name.
    while start > 1 and _plain(words[start - 1]) in SURNAME_PREFIXES:
        start -= 1
    return (_plain("".join(words[start:])), _plain("".join(words[:start])))


# ─── RECOMMENDATION ───────────────────────────────────────────────
def recommend(advisers, title, keywords):
    """advisers: rows from the `advisers` table. Returns matches, A to Z by surname.
    Only `keywords` is used for matching; `title` is accepted but ignored."""
    checks = [(tag, find_areas(tag)) for tag in split_keywords(keywords)]

    results = []
    for row in advisers:
        matches, used = [], set()
        for area in read_skills(row.get("calculated_skills_json")):
            found = [{"word": tag, "reason": areas[area]} for tag, areas in checks if area in areas]
            if found:
                matches.append({"skill": area, "found": found})
                used.update(hit["word"] for hit in found)
        if not matches:
            continue
        current = row.get("current_slots") or 0
        maximum = row["max_slots"] if row.get("max_slots") is not None else 5
        results.append({
            "id": row["id"],
            "name": row["name"],
            "current_slots": current,
            "max_slots": maximum,
            "is_full": current >= maximum,
            "matched_keywords": [tag for tag, _ in checks if tag in used],
            "matches": matches,
        })
    return sorted(results, key=lambda r: surname_key(r["name"]))
