"""Checks that each operation note reaches --help and the skill reference."""
import unittest
from pathlib import Path

from extract_api_spec import load_collections, merge_folders
from generate_cli import generate_area_file
from generate_skills import generate_command_reference
from operation_notes import OPERATION_NOTES, note_for, unused_notes

GET_USER = {'command': 'get', 'method': 'GET', 'path': '/organization/{orgid}/user/{id}'}


class OperationNotesTest(unittest.TestCase):
    def test_every_note_matches_a_collection_route(self):
        here = Path(__file__).parent
        collections = load_collections(here / 'postman', here / 'supplemental')
        spec = {name: merge_folders(folders) for name, folders in collections.items()}
        self.assertEqual(unused_notes(spec), [])

    def test_a_note_whose_route_is_gone_is_reported(self):
        spec = {'Webex Contact Center': [{'group': 'users', 'endpoints': [GET_USER]}]}
        self.assertIn('Webex Contact Center: PUT /organization/{orgid}/user/{id}', unused_notes(spec))
        self.assertNotIn('Webex Contact Center: GET /organization/{orgid}/user/{id}', unused_notes(spec))

    def test_a_note_is_in_the_operation_table(self):
        source, _, _ = generate_area_file('cc', 'Webex Contact Center', 'cc', False,
                                          [{'group': 'users', 'endpoints': [dict(GET_USER)]}], paging_overrides={})
        note = note_for('Webex Contact Center', 'GET', '/organization/{orgid}/user/{id}')
        self.assertTrue(note)
        self.assertIn(f'Notes: "{note}"', source)

    def test_a_route_without_a_note_has_none(self):
        endpoint = {'command': 'list', 'method': 'GET', 'path': '/organization/{orgid}/team'}
        source, _, _ = generate_area_file('cc', 'Webex Contact Center', 'cc', False,
                                          [{'group': 'team', 'endpoints': [endpoint]}], paging_overrides={})
        self.assertNotIn('Notes:', source)

    def test_a_note_is_listed_under_its_group_in_the_skill_reference(self):
        block = generate_command_reference('cc', [{'group': 'users', 'endpoints': [GET_USER]}],
                                           'Webex Contact Center')
        note = note_for('Webex Contact Center', 'GET', '/organization/{orgid}/user/{id}')
        self.assertIn(f'| `get` | — |\n\n- `get`: {note}\n', block)

    def test_notes_are_single_paragraphs(self):
        for notes in OPERATION_NOTES.values():
            for note in notes.values():
                self.assertNotIn('\n', note)


if __name__ == '__main__':
    unittest.main()
