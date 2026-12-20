import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from sync_shorts import sync


def playlist(*entries):
    return f"""<feed xmlns="http://www.w3.org/2005/Atom"
        xmlns:yt="http://www.youtube.com/xml/schemas/2015"
        xmlns:media="http://search.yahoo.com/mrss/">
        <yt:playlistId>PLVpiBDI1Ti5A</yt:playlistId>
        <yt:channelId>UCIpGx7F3BEvudNLrWLBU3lw</yt:channelId>
        {''.join(entries)}
    </feed>""".encode()


def entry(video_id, title, published="2026-12-19T23:58:59+00:00", description="", duration=""):
    return f"""<entry>
        <yt:videoId>{video_id}</yt:videoId>
        <yt:channelId>UCIpGx7F3BEvudNLrWLBU3lw</yt:channelId>
        <title>{title}</title>
        <published>{published}</published>
        <media:group>
            <media:content duration="{duration}"/>
            <media:description>{description}</media:description>
        </media:group>
    </entry>"""


class SyncShortsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "shorts.json"

    def test_featured_short_uses_curated_copy_and_public_duration(self):
        title = "One Prompt, Two Chips. How NVIDIA and Cerebras Work Together"
        responses = {
            "https://www.youtube.com/feeds/videos.xml?playlist_id=PLVpiBDI1Ti5A":
                playlist(entry("evj6VUOMRfw", title)),
            "https://www.youtube.com/shorts/evj6VUOMRfw":
                b'<meta itemprop="duration" content="PT0M59S">',
        }
        sync(self.output, responses.__getitem__)
        self.assertEqual(json.loads(self.output.read_text()), [{
            "id": "evj6VUOMRfw",
            "title": title,
            "description": "An NVIDIA GPU reads the prompt. A Cerebras wafer generates "
                           "the answer, one token at a time. How does the handoff work?",
            "tags": ["Multi-silicon", "GPU", "SRAM"],
            "duration": "0:59",
            "article": "https://gimletlabs.ai/blog/gpus-to-wafers",
        }])

    def test_new_short_gets_copy_and_duration_from_the_feed(self):
        feed = playlist(entry("abc123_x-Yz", "Cache &amp; bandwidth", description="""
            How does a cache work?
            Longer details follow.
            https://gimletlabs.ai/blog/cache
            #GPU #HBM #Cache #ArithmeticallyIntense""", duration="63"))
        sync(self.output, lambda url: feed)
        self.assertEqual(json.loads(self.output.read_text()), [{
            "id": "abc123_x-Yz",
            "title": "Cache & bandwidth",
            "description": "How does a cache work?",
            "tags": ["GPU", "HBM", "Cache"],
            "duration": "1:03",
            "article": "https://gimletlabs.ai/blog/cache",
        }])

    def test_only_four_distinct_newest_publications_are_written(self):
        feed = playlist(
            entry("aaaaaaaaaaa", "Old", "2026-12-01T00:00:00Z"),
            entry("bbbbbbbbbbb", "Second", "2026-12-15T03:00:00+00:00"),
            entry("ccccccccccc", "First", "2026-12-14T23:00:00-08:00"),
            entry("ccccccccccc", "First", "2026-12-14T23:00:00-08:00"),
            entry("ddddddddddd", "Fourth", "2026-12-04T00:00:00Z"),
            entry("eeeeeeeeeee", "Third", "2026-12-12T00:00:00Z"),
        )
        sync(self.output, lambda url: feed if "/feeds/" in url else b"")
        self.assertEqual([card["title"] for card in json.loads(self.output.read_text())],
                         ["First", "Second", "Third", "Fourth"])

    def test_excludes_untrusted_links_and_non_topic_hashtags(self):
        feed = playlist(entry("abc123_x-Yz", "Why SRAM?", description="""
            #Shorts #ArithmeticallyIntense #GPU #GPU
            https://gimletlabs.ai.evil.example/blog/attack
            http://gimletlabs.ai/blog/insecure
            https://example.org/?to=https://gimletlabs.ai/blog/unrelated
            How does SRAM work? #SRAM""", duration="42"))
        sync(self.output, lambda url: feed)
        card, = json.loads(self.output.read_text())
        self.assertEqual(card["article"], "")
        self.assertEqual(card["description"], "How does SRAM work?")
        self.assertEqual(card["tags"], ["GPU", "SRAM"])

    def test_bad_feed_leaves_last_successful_file_untouched(self):
        previous = '[{"id":"aaaaaaaaaaa","duration":"0:42"}]\n'
        self.output.write_text(previous)
        good = entry("bbbbbbbbbbb", "Valid")
        for feed in [
            b"<feed>",
            playlist(),
            playlist(good).replace(b"PLVpiBDI1Ti5A", b"AnotherPlaylist"),
            playlist(good).replace(b"UCIpGx7F3BEvudNLrWLBU3lw", b"OtherChannel"),
            playlist(good.replace("UCIpGx7F3BEvudNLrWLBU3lw", "OtherChannel")),
            playlist(entry("../bad/path", "Bad ID")),
            playlist(entry("bbbbbbbbbbb", "  ")),
            playlist(entry("bbbbbbbbbbb", "Bad date", "yesterday")),
            playlist(entry("bbbbbbbbbbb", "Unknown time zone", "2026-12-18T10:30:00")),
        ]:
            with self.subTest(feed=feed):
                with self.assertRaises((ET.ParseError, ValueError)):
                    sync(self.output, lambda url: feed)
                self.assertEqual(self.output.read_text(), previous)

    def test_unavailable_duration_keeps_previous_time_only_for_that_video(self):
        self.output.write_text('[{"id":"aaaaaaaaaaa","duration":"0:42"}]')

        def get(url):
            if "/feeds/" in url:
                return playlist(entry("bbbbbbbbbbb", "New"), entry("aaaaaaaaaaa", "Updated"))
            raise TimeoutError("Duration unavailable")

        sync(self.output, get)
        self.assertEqual([(card["title"], card["duration"])
                          for card in json.loads(self.output.read_text())],
                         [("New", ""), ("Updated", "0:42")])

    def test_missing_optional_fields_use_empty_values(self):
        self.output.write_text('[{"id":"aaaaaaaaaaa"}]')
        feed = playlist(entry("aaaaaaaaaaa", "Short"))
        html = b"<meta itemprop='duration' content='PT9S'>"
        sync(self.output, lambda url: feed if "/feeds/" in url else html)
        self.assertEqual(json.loads(self.output.read_text()), [{
            "id": "aaaaaaaaaaa", "title": "Short", "description": "",
            "tags": [], "duration": "0:09", "article": "",
        }])
