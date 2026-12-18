"""feedname.tidy: a feed's own title as the name it gets when added (#5409)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import feedname  # noqa: E402


class Tidy(unittest.TestCase):
    def check(self, cases):
        for title, want in cases:
            with self.subTest(title=title):
                self.assertEqual(feedname.tidy(title), want)

    def test_generic_endings_go(self):
        self.check([
            ("The Verge - All Posts", "The Verge"),
            ("Ars Technica - All content", "Ars Technica"),
            ("BBC News - Home", "BBC News"),
            ("NYT > Top Stories", "NYT"),
            ("Engadget RSS Feed", "Engadget"),
            ("Phoronix Feed", "Phoronix"),
            ("Yle Uutiset | Tuoreimmat uutiset", "Yle Uutiset"),
            ("Kottke.org - Home - Kottke.org", "Kottke.org"),
        ])

    def test_tagline_after_the_site_goes(self):
        self.check([
            ("MacRumors: Mac News and Rumors - All Stories", "MacRumors"),
            ("MacRumors: Mac News and Rumors", "MacRumors"),
            ("kottke.org – home of fine hypertext products", "kottke.org"),
            ("My Site – Just another WordPress site", "My Site"),
        ])

    def test_sections_stay(self):
        self.check([
            ("BBC News - Technology", "BBC News - Technology"),
            ("World news | The Guardian", "World news | The Guardian"),
            ("Ars Technica - Apple - All content", "Ars Technica - Apple"),
        ])

    def test_plain_titles_stay(self):
        self.check([
            ("Daring Fireball", "Daring Fireball"),
            ("Hacker News", "Hacker News"),
            ("Stratechery by Ben Thompson", "Stratechery by Ben Thompson"),
            ("Mac News: what's new", "Mac News: what's new"),
            ("", ""),
            ("  Six   Colors ", "Six Colors"),
        ])

    def test_unclear_start_keeps_it_all(self):
        # The part before the separator isn't plainly a site's name: a long name beats one that says nothing
        self.check([
            ("Blog: thoughts on software and life", "Blog: thoughts on software and life"),
            ("AI: news from the labs every day", "AI: news from the labs every day"),
            ("AI - All Stories", "AI - All Stories"),
            ("News - All Stories", "News - All Stories"),
            ("Notes from a small island in the north: weekly letters", "Notes from a small island in the north: weekly letters"),
        ])

    def test_times_and_urls_are_not_separators(self):
        self.check([
            ("Radio 10:30 show", "Radio 10:30 show"),
            ("Jean-Luc's blog", "Jean-Luc's blog"),
        ])


class NameFor(unittest.TestCase):
    def test_a_name_taken_keeps_the_whole_title(self):
        # Two sections of one site: the second would get the first one's name (review of #5409)
        self.assertEqual(feedname.name_for("BBC News - Home", ["BBC News"]), "BBC News - Home")
        self.assertEqual(feedname.name_for("Hacker News: Newest", ["hacker news"]), "Hacker News: Newest")
        self.assertEqual(feedname.name_for("The Verge - All Posts", ["BBC News"]), "The Verge")


if __name__ == "__main__":
    unittest.main()
