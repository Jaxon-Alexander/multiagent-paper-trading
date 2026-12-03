"""Ensure required third-party imports stay declared in the install metadata."""
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DependencyMetadataTests(unittest.TestCase):
    def test_runtime_dependencies_cover_all_project_imports(self):
        cfg = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        installed = {dep.split('>')[0].split('=')[0].split('<')[0].strip().lower()
                     for dep in cfg['project']['dependencies']}
        self.assertTrue({'alpaca-py', 'google-genai', 'python-dotenv', 'jsonschema',
                         'streamlit'} <= installed)
        self.assertIn('pytest', ' '.join(cfg['project']['optional-dependencies']['dev']))

    def test_requirement_aliases_install_the_project(self):
        for name in ('requirements.txt', 'requirements-ui.txt'):
            content = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn('-e .', content)
