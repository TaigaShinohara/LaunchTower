"""Exercise the exact script passed to Chrome without opening a browser or a store."""
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch

from play_screen import EXTRACT, active_release


class PlayScreenTests(unittest.TestCase):
    def test_unreadable_output_is_not_evidence(self):
        for raw in ("", "{}", "[]", "not JSON", '{"build":5}'):
            with patch("play_screen.subprocess.run") as run, self.assertRaises(ValueError):
                run.return_value.stdout = raw
                active_release()

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_extractor_reads_one_visible_row_and_rejects_ambiguity(self):
        fixture = """
        const location = {origin:'https://play.google.com', pathname:'/console/developers/111/app/222'};
        const node = (innerText, children={}, shown=true) => ({
          innerText, checkVisibility:()=>shown, getClientRects:()=>[{}], closest:()=>null,
          querySelectorAll:s=>children[s.split(',')[0]]||[]
        });
        const row = node('', {td:['内部テスト','42','公開済み'].map(t=>node(t))});
        const rows = [node('',{},false), row];
        const headers = ['トラック','バージョン コード','ステータス'].map(t=>node(t));
        const main = node('',{table:[node('',{th:headers,tr:rows})]});
        const document = {...node('',{main:[main]}),readyState:'complete'};
        const extract = () => """ + EXTRACT + """;
        const result = [JSON.parse(extract())];
        rows.push(row); result.push(extract());
        rows.pop(); headers.pop(); result.push(extract());
        document.hidden=true; result.push(extract());
        console.log(JSON.stringify(result));
        """
        row, duplicate, missing, hidden = json.loads(subprocess.check_output(["node", "-e", fixture], text=True))
        self.assertEqual((row["track"], row["build"], row["status"]), ("内部テスト", "42", "公開済み"))
        self.assertEqual((duplicate, missing, hidden), ("", "", ""))
