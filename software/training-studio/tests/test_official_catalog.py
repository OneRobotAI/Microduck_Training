import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from training_studio import official_catalog as catalog
from training_studio.service import atomic_json


class CatalogTests(unittest.TestCase):
    def test_source_is_never_executed(self):
        with patch.object(catalog, "read", return_value="""
raise RuntimeError()
register_mjlab_task(task_id="Mjlab-Spin-Flat-MicroDuck")
register_mjlab_task(task_id="../unsafe")
"""):
            self.assertEqual(catalog.source_tasks("a"*40)["ids"], ["Mjlab-Spin-Flat-MicroDuck"])

    def test_offline_cache_and_independent_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            store = catalog.OfficialCatalog(Path(folder), atomic_json)
            source = {"revision":"b"*40,"ids":["Mjlab-Spin-Flat-MicroDuck"]}
            with patch.object(catalog, "latest_tasks", return_value=source), patch.object(
                    catalog, "latest_models", side_effect=OSError("offline")):
                store._update()
            cached = catalog.OfficialCatalog(Path(folder), atomic_json).state()
            self.assertEqual(cached["official_catalog"]["tasks"], source)
            self.assertEqual(cached["official_catalog"]["version"], "V11")
            self.assertEqual(len(cached["official_catalog"]["errors"]), 1)
            self.assertEqual(len(cached["pretrained_models"]), 21)

    def test_release_tags_are_numeric(self):
        with patch.object(catalog, "read", return_value='{"tags":[{"name":"v12","targetCommit":"'+'a'*40+
                          '"},{"name":"v9","targetCommit":"'+'b'*40+'"}]}'), patch.object(catalog, "release") as load:
            catalog.latest_models([{"version":"V11","revision":"c"*40}])
            load.assert_called_once_with(12, "a"*40)
