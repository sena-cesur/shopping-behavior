"""Shopping sites counted in this project. Edit this list to fit your own habits.

domains: a visit counts if the host is this domain or one of its subdomains.
terms:   a Google search counts if it contains one of these words.
         Leave terms empty for names that are also everyday words (e.g. mango).
"""
import re
import unicodedata

SITES = {
    "trendyol": {"domains": ["trendyol.com", "ty.gl"], "terms": ["trendyol", "trend yol"]},
    "hepsiburada": {"domains": ["hepsiburada.com"], "terms": ["hepsiburada", "hepsi burada"]},
    "amazon": {"domains": ["amazon.com.tr", "amazon.com", "amazon.de", "amazon.co.uk"], "terms": ["amazon"]},
    "n11": {"domains": ["n11.com"], "terms": ["n11"]},
    "ciceksepeti": {"domains": ["ciceksepeti.com"], "terms": ["ciceksepeti", "cicek sepeti"]},
    "pazarama": {"domains": ["pazarama.com"], "terms": ["pazarama"]},
    "temu": {"domains": ["temu.com"], "terms": ["temu"]},
    "aliexpress": {"domains": ["aliexpress.com"], "terms": ["aliexpress"]},
    "shein": {"domains": ["shein.com", "shein.com.tr"], "terms": ["shein"]},
    "zara": {"domains": ["zara.com"], "terms": ["zara"]},
    "bershka": {"domains": ["bershka.com"], "terms": ["bershka"]},
    "stradivarius": {"domains": ["stradivarius.com"], "terms": ["stradivarius"]},
    "pullandbear": {"domains": ["pullandbear.com"], "terms": ["pull and bear", "pull bear", "pullandbear"]},
    "hm": {"domains": ["hm.com"], "terms": ["h m", "hm"]},
    "mango": {"domains": ["mango.com"], "terms": []},
    "koton": {"domains": ["koton.com"], "terms": ["koton"]},
    "lcwaikiki": {"domains": ["lcw.com", "lcwaikiki.com"], "terms": ["lcw", "lc waikiki", "lcwaikiki"]},
    "defacto": {"domains": ["defacto.com.tr", "defacto.com"], "terms": ["defacto"]},
    "boyner": {"domains": ["boyner.com.tr"], "terms": ["boyner"]},
    "beymen": {"domains": ["beymen.com"], "terms": ["beymen"]},
    "morhipo": {"domains": ["morhipo.com"], "terms": ["morhipo"]},
    "nike": {"domains": ["nike.com"], "terms": ["nike"]},
    "adidas": {"domains": ["adidas.com.tr", "adidas.com"], "terms": ["adidas"]},
    "gratis": {"domains": ["gratis.com"], "terms": []},
    "watsons": {"domains": ["watsons.com.tr"], "terms": ["watsons"]},
    "sephora": {"domains": ["sephora.com.tr", "sephora.com"], "terms": ["sephora"]},
    "ikea": {"domains": ["ikea.com.tr", "ikea.com"], "terms": ["ikea"]},
    "dolap": {"domains": ["dolap.com"], "terms": []},
    # More sites were listed here; their names were removed before publishing, for privacy.
}

# Same company, but not shopping.
EXCLUDED_HOSTS = ["aws.amazon.com", "music.amazon.com", "developer.amazon.com", "partner.trendyol.com"]

# Small shops are found by their page addresses instead of by name: a host counts
# as a shop if it has any product, collection or cart page.
SHOP_PAGE = re.compile(r"/(products?|collections?|sepet\w*|cart|checkouts?|urun\w*|basket|magaza|kategori)([/?\-]|$)")
NOT_SHOPS = [       # these hosts match the pattern but sell courses, travel, food, tickets or used goods
    # The names were removed before publishing, for privacy.
]


def _is_under(host, domain):
    return host == domain or host.endswith("." + domain)


def site_from_host(host):
    """Return the shopping site a host belongs to, or None."""
    host = (host or "").lower()
    if any(_is_under(host, d) for d in EXCLUDED_HOSTS):
        return None
    for site, spec in SITES.items():
        if any(_is_under(host, d) for d in spec["domains"]):
            return site
    return None



def shop_hosts(pages):
    """Hosts with a product, collection or cart page. pages are "host/path?query" strings."""
    found = {page.split("/")[0] for page in pages if SHOP_PAGE.search(page)}
    return {host for host in found if not any(_is_under(host, d) for d in NOT_SHOPS)}


def normalize(text):
    """Lowercase, drop Turkish accents, and turn punctuation into spaces."""
    text = unicodedata.normalize("NFKD", text.lower()).replace("ı", "i")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def site_from_query(query):
    """Return the shopping site named in a Google search, or None."""
    padded = f" {normalize(query)} "
    for site, spec in SITES.items():
        if any(f" {term} " in padded for term in spec["terms"]):
            return site
    return None
