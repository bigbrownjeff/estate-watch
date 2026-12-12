#!/usr/bin/env python3
"""memory-family-merge: a single note joins its family word for word, its original is archived, the index keeps one
keyword for it, and a note the rules mark private stays single. Run: python3 local-tools/tests/test_memory_family_merge.py"""
import json, os, subprocess, sys, tempfile, unittest

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'memory-family-merge')
FAMILY = '''---
name: family-lanes
description: "Lane and brief doctrine: 1 rules merged verbatim on 2026-11-27, one section per original memory, headed by its old file name"
---

# Lane and brief doctrine

1 memories merged on 27 Nov 2026. Each section below is one original memory.

## old-lane-rule

> type: feedback · description: an old rule

Old body.
'''
INDEX = '''# Memory index

## Families (one keyword per rule)
- [Lane and brief doctrine](family-lanes.md) (1): old lane rule

## Binding rules
- [Briefs name files](brief-names-every-file.md) · [Private note](private-note.md)
- [Kept rule](an-instruction-can-be-the-answer.md)
'''
RULES = """import re
TITLES = {'lanes': 'Lane and brief doctrine'}
def fam(r):
    n = r['f'][:-3]
    if re.search(r'^private-', n): return '_private'
    if re.search(r'lane|brief', n): return 'lanes'
    return '_individual'
def kw(name, fam): return ' '.join(name.split('-')[:4])
"""
def note(name, typ, body): return '---\nname: %s\ndescription: "about %s"\nmetadata:\n  type: %s\n---\n\n%s\n' % (name, name, typ, body)

class T(unittest.TestCase):
    def run_tool(self, mode, tree, out):
        rules = os.path.join(out, 'rules.py'); open(rules, 'w').write(RULES)
        return subprocess.run([sys.executable, TOOL, mode, '--tree', tree, '--out', out, '--date', '2026-12-12', '--rules', rules], capture_output=True, text=True)
    def test_merge(self):
        with tempfile.TemporaryDirectory() as d:
            tree = os.path.join(d, 'tree'); out = os.path.join(d, 'out'); os.makedirs(tree); os.makedirs(out)
            body = 'A brief names every file.\n\n**Why:** a lane guessed.\n\n## A heading inside the body\n\nMore text, with a | pipe.'
            open(os.path.join(tree, 'family-lanes.md'), 'w').write(FAMILY); open(os.path.join(tree, 'MEMORY.md'), 'w').write(INDEX)
            open(os.path.join(tree, 'brief-names-every-file.md'), 'w').write(note('brief-names-every-file', 'feedback', body))
            open(os.path.join(tree, 'private-note.md'), 'w').write(note('private-note', 'feedback', 'Private.'))
            open(os.path.join(tree, 'an-instruction-can-be-the-answer.md'), 'w').write(note('an-instruction-can-be-the-answer', 'feedback', 'Kept.'))
            p = self.run_tool('plan', tree, out); self.assertEqual(p.returncode, 0, p.stderr); self.assertIn('== lanes (1): brief-names-every-file', p.stdout)
            self.assertTrue(os.path.exists(os.path.join(tree, 'brief-names-every-file.md')), 'plan must not change the tree')
            a = self.run_tool('apply', tree, out); self.assertEqual(a.returncode, 0, a.stderr + a.stdout)
            fam = open(os.path.join(tree, 'family-lanes.md')).read()
            self.assertIn('\n## brief-names-every-file\n', fam); self.assertIn(body, fam); self.assertIn('Old body.', fam)
            self.assertIn(': 2 rules merged verbatim on 2026-11-27 and 2026-12-12, one section', fam)
            self.assertFalse(os.path.exists(os.path.join(tree, 'brief-names-every-file.md')))
            self.assertTrue(os.path.exists(os.path.join(out, 'originals', 'brief-names-every-file.md')))
            self.assertTrue(os.path.exists(os.path.join(tree, 'private-note.md')), 'a note the rules mark private stays single')
            self.assertTrue(os.path.exists(os.path.join(tree, 'an-instruction-can-be-the-answer.md')))
            idx = open(os.path.join(tree, 'MEMORY.md')).read()
            self.assertIn('(family-lanes.md) (2): old lane rule; brief names every file', idx)
            self.assertNotIn('brief-names-every-file.md', idx); self.assertIn('private-note.md', idx); self.assertIn('an-instruction-can-be-the-answer.md', idx)
            self.assertIn('brief-names-every-file.md', json.load(open(os.path.join(out, 'manifest.json'))))
            again = self.run_tool('apply', tree, out); self.assertEqual(again.returncode, 0); self.assertIn('nothing to merge', again.stdout)
    def test_hand_ruling_and_duplicate_heading(self):
        with tempfile.TemporaryDirectory() as d:
            tree = os.path.join(d, 'tree'); out = os.path.join(d, 'out'); os.makedirs(tree); os.makedirs(out)
            open(os.path.join(tree, 'family-lanes.md'), 'w').write(FAMILY); open(os.path.join(tree, 'MEMORY.md'), 'w').write(INDEX)
            open(os.path.join(tree, 'old-lane-rule.md'), 'w').write(note('old-lane-rule', 'feedback', 'A newer copy of a rule already in the family.'))
            open(os.path.join(tree, 'some-odd-note.md'), 'w').write(note('some-odd-note', 'feedback', 'Odd.'))
            json.dump({'some-odd-note': 'lanes'}, open(os.path.join(out, 'hand.json'), 'w'))
            p = self.run_tool('plan', tree, out)
            self.assertIn('_dup:family-lanes.md (1): old-lane-rule', p.stdout); self.assertIn('== lanes (1): some-odd-note', p.stdout)
            a = self.run_tool('apply', tree, out); self.assertEqual(a.returncode, 0, a.stderr + a.stdout)
            self.assertTrue(os.path.exists(os.path.join(tree, 'old-lane-rule.md')), 'a name that already heads a section is never merged twice')
            self.assertEqual(open(os.path.join(tree, 'family-lanes.md')).read().count('\n## old-lane-rule\n'), 1)

if __name__ == '__main__':
    unittest.main()
