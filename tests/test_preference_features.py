"""Pure, offline checks for comparing visual observations."""

import json
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "classify-design-figure" / "scripts"))
from preference_features import FACETS, compare_profiles, contrast_profile, normalize_profile


def layout(**detail):
    return normalize_profile({}, {"layout": detail})


class PreferenceFeatures(unittest.TestCase):
    def test_merge_and_round_trip(self):
        traits = {"Visual_Style": ["Ａｒｔ  Deco", "art deco", "水彩"]}
        features = {
            "visual_style": {"tags": ["ART DECO", "Ink"], "description": "Deep blue 水彩"},
            "color_palette": {"colors": {"Cover.Accent": "#Aa66fe"}},
            "layout": {"points": {"cover.title": [.5, .1], "body.title": [.25, .3]}},
            "imagery": {"tags": [], "points": {}},
        }
        profile = normalize_profile(traits, features)
        self.assertEqual(profile["visual_style"], {
            "tags": ["art deco", "ink", "水彩"], "description": "Deep blue 水彩",
        })
        self.assertEqual(profile["color_palette"]["colors"], {"cover.accent": "#AA66FE"})
        self.assertNotIn("imagery", profile)
        restored = json.loads(json.dumps(profile, allow_nan=False))
        self.assertEqual(normalize_profile({}, restored), profile)
        features["layout"]["points"]["body.title"][0] = 0
        self.assertEqual(profile["layout"]["points"]["body.title"], [.25, .3])

    def test_all_facets_identical(self):
        profile = normalize_profile({}, {
            "visual_style": {"description": "Ink on paper"},
            "color_palette": {"colors": {"accent": "#996600"}},
            "layout": {"boxes": {"body.title": [.1, .2, .6, .3]}},
            "typography": {"sizes": {"heading": 32}, "order": ["title", "subtitle"]},
            "imagery": {"points": {"focus": [.5, .5]}},
            "information_density": {"ratios": {"negative_space": .45}},
            "text_capacity": {"sizes": {"lines": 0}},
        })
        self.assertEqual(set(profile), FACETS)
        self.assertEqual(compare_profiles(profile, profile), dict.fromkeys(FACETS, 1))
        self.assertEqual(contrast_profile(profile, profile, profile), dict.fromkeys(FACETS, 0))

    def test_tags_match_once_and_use_the_strongest_score(self):
        left = layout(tags=["photo", "grid", "columns", "GRID"])
        right = layout(tags=["photo", "panels"])
        self.assertAlmostEqual(compare_profiles(left, right)["layout"], 1 / 4)

        def semantic(facet, a, b):
            self.assertEqual(facet, "layout")
            self.assertNotIn("photo", (a, b))
            return .8 if "grid" in (a, b) else .6

        for a, b in ((left, right), (right, left)):
            self.assertAlmostEqual(compare_profiles(a, b, semantic)["layout"], 1.8 / 3.2)
        self.assertEqual(compare_profiles(layout(tags=["other"]), right), {"layout": 0})

    def test_prose_requires_evidence(self):
        a = layout(description="Headline on top")
        b = layout(description="Heading above the photo")
        self.assertEqual(compare_profiles(a, b), {})
        self.assertEqual(compare_profiles(a, b, lambda *_: None), {})
        self.assertEqual(compare_profiles(a, b, lambda *_: 0), {"layout": 0})
        self.assertEqual(compare_profiles(a, b, lambda *_: .75), {"layout": .75})
        self.assertEqual(compare_profiles(a, layout(description="ＨEADLINE on top")), {"layout": 1})
        self.assertEqual(contrast_profile(a, a, b), {})
        self.assertEqual(contrast_profile(a, a, b, lambda *_: 0), {"layout": 1})
        self.assertEqual(contrast_profile(a, a, b, lambda *_: .75), {"layout": .25})

    def test_common_tags_do_not_create_contrast(self):
        center = layout(tags=["居中"])
        both = layout(tags=["居中", "对称"])
        missed = layout(tags=["网格"])
        self.assertEqual(compare_profiles(center, both), {"layout": .5})
        self.assertEqual(contrast_profile(center, center, both), {"layout": 0})
        self.assertEqual(contrast_profile(center, both, center), {"layout": 0})
        self.assertEqual(contrast_profile(both, both, center), {"layout": .5})
        self.assertEqual(compare_profiles(center, missed, lambda *_: None), {"layout": 0})
        self.assertEqual(contrast_profile(center, both, missed, lambda *_: .25), {"layout": .75})

    def test_normalized_distances(self):
        cases = [
            ("ratios", .25, .75, .5),
            ("sizes", 12, 24, .5),
            ("sizes", 0, 12, 0),
            ("points", [0, 0], [1, 1], 0),
            ("points", [.25, .25], [.75, .75], .5),
            ("boxes", [0, 0, .5, 1], [.25, 0, .5, 1], 1 / 3),
            ("boxes", [0, 0, .5, .5], [.5, .5, .5, .5], 0),
            ("colors", "#000000", "#FFFFFF", 0),
            ("colors", "#000000", "#333333", .8),
        ]
        for field, a, b, expected in cases:
            with self.subTest(field=field):
                left, right = [layout(**{field: {"cover.hero": x}}) for x in (a, b)]
                self.assertAlmostEqual(compare_profiles(left, right)["layout"], expected)
                self.assertAlmostEqual(compare_profiles(right, left)["layout"], expected)

    def test_order_uses_shared_role_pairs(self):
        left = layout(order=["title", "image", "call to action"])
        right = layout(order=["logo", "image", "title", "call to action"])
        self.assertAlmostEqual(compare_profiles(left, right)["layout"], 2 / 3)
        self.assertEqual(compare_profiles(left, layout(order=["image", "title"])), {"layout": 0})
        self.assertEqual(compare_profiles(left, layout(order=["logo", "image"])), {})
        # Both pairs have two roles, but the three profiles share only one.
        chosen = layout(order=["title", "image"])
        other = layout(order=["call to action", "image"])
        self.assertEqual(contrast_profile(left, chosen, other), {})

    def test_missing_data_and_field_weights(self):
        a = layout(tags=["grid"], ratios={"cover.text": .1, "body.text": .1}, sizes={"logo": 100})
        b = layout(tags=["freeform"], ratios={"cover.text": .1, "body.text": .1}, sizes={"text": 10})
        self.assertEqual(compare_profiles(a, b), {"layout": .5})
        self.assertEqual(compare_profiles(a, layout(points={"cover.text": [0, 0]})), {})
        self.assertEqual(compare_profiles({}, a), {})

    def test_contrast_uses_the_same_keys_in_all_three(self):
        candidate = layout(tags=["grid"], ratios={"cover.text": .75, "body.text": .1})
        chosen = layout(tags=["grid"], ratios={"cover.text": .5, "body.text": .9})
        other = layout(ratios={"cover.text": 0})
        self.assertAlmostEqual(contrast_profile(candidate, chosen, other)["layout"], .5)
        self.assertAlmostEqual(contrast_profile(candidate, other, chosen)["layout"], -.5)
        self.assertEqual(contrast_profile(candidate, chosen, layout(ratios={"other": .1})), {})
        self.assertEqual(contrast_profile(candidate, chosen, {}), {})

    def test_reject_malformed_profiles(self):
        invalid = [
            (None, {}), ({}, []), ({"style": []}, {}), ({"layout": "hero"}, {}),
            ({"layout": [True]}, {}), ({}, {"layout": None}), ({}, {"unknown": {}}),
            ({"layout": [], "LAYOUT": []}, {}),
        ]
        invalid.extend(({}, {"layout": detail}) for detail in [
            {"unexpected": []}, {"description": " "}, {"description": "a" * 2049},
            {"tags": ["bad\0tag"]}, {"tags": ["x"] * 33}, {"tags": ["a" * 161]},
            {"order": ["logo", "Logo"]}, {"order": "abc"},
            {"points": {"a": [1]}}, {"points": {"a": [-1, 0]}}, {"points": {"a": [0, True]}},
            {"boxes": {"a": [.3, 0, 1, 1]}}, {"boxes": {"a": [0, 0, .5, 0]}},
            {"ratios": {"a": 1.1}}, {"ratios": {"a": "1"}}, {"ratios": {"a": float("nan")}},
            {"sizes": {"a": -1}}, {"sizes": {"a": float("inf")}}, {"sizes": {"a": 10**400}},
            {"sizes": {"a": 0, "Ａ": 1}}, {"sizes": {str(i): 1 for i in range(65)}},
            {"colors": {"accent": "#ff00gz"}}, {"colors": []}, {"colors": {"": "#000000"}},
        ])
        for traits, features in invalid:
            with self.subTest(traits=traits, features=features), self.assertRaises(ValueError):
                normalize_profile(traits, features)

    def test_reject_invalid_semantic_scores(self):
        for invalid in (True, "no", -1, 1.01, float("nan"), float("inf")):
            with self.subTest(score=invalid), self.assertRaises(ValueError):
                compare_profiles(layout(tags=["a"]), layout(tags=["b"]), lambda *_: invalid)


if __name__ == "__main__":
    unittest.main()
