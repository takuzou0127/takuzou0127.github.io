# -*- coding: utf-8 -*-
import importlib.util, os
s = importlib.util.spec_from_file_location("g", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gov-news.py"))
g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
c = lambda t, b="": g.classify(t, b)[0]
assert c("Congressional Bill S. 6088 Signed into Law") == 3 and c("Congressional Bills Signed into Law", "On Friday the President signed: S. 6088, which") == 3
assert c("Congressional Bills H.R. 1, S.6088 Signed") == 3 and c("Congressional Bill S. 6088 Vetoed") == 3
assert c("Congressional Bill H.R. 6088 Signed into Law") == 0 and c("Congressional Bill S. 60881 Signed into Law") == 0
assert c("Additions and Revisions to the Entity List") == 2 and c("Adjusting Imports of Semiconductors") == 2
assert c("Presidential Message on Christmas", "peace") == 0 and c("Presidential Message on Christmas", "semiconductor") == 1
R = b"""<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>A &amp;#8217;s</title><link>x</link><pubDate>Thu, 24 Dec 2026 17:30:00 +0000</pubDate><content:encoded>&lt;p&gt;S. 6088&lt;/p&gt;</content:encoded></item></channel></rss>"""
assert g.feed(R)[0][1] == "A \u2019s" and g.bill(g.feed(R)[0][3])
try:
    g.feed(b"<rss><channel/></rss>"); raise SystemExit("空の配信を通した")
except ValueError:
    print("ok")
