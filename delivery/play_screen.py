"""Read only the selected release in the active Chrome tab on macOS."""
import json
import subprocess

from requirements import console_source
from stores import play_track_name
from storestate import release_state

# No page text, query strings or credentials leave Chrome. Unknown layouts fail closed.
EXTRACT = r"""(() => {
  const visible = e => e.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})
    && e.getClientRects().length && !e.closest('[aria-hidden="true"],[inert]');
  const all = (root, selector) => Array.from(root.querySelectorAll(selector)).filter(visible);
  const only = xs => xs.length === 1 ? xs[0] : null;
  const text = e => e.innerText.trim();
  if (location.origin !== 'https://play.google.com' || document.readyState !== 'complete'
      || document.hidden || all(document, '[aria-busy="true"],[role="dialog"]').length) return '';
  const main = only(all(document,'main,[role="main"]'));
  if (!main) return '';
  const candidates = [];
  for (const table of all(main,'table,[role="table"]')) {
    const headers = all(table,'th,[role="columnheader"]').map(text);
    const index = re => only(headers.map((h,i)=>re.test(h)?i:null).filter(i=>i!==null));
    const track = index(/^(Track|トラック)$/i);
    const build = index(/^(Version code|バージョン コード|バージョンコード)$/i);
    const status = index(/^(Release status|Status|ステータス|リリースのステータス)$/i);
    if (build === null || status === null) continue;
    for (const row of all(table,'tr,[role="row"]')) {
      const cells = all(row,'td,[role="cell"]');
      if (!cells.length) continue;
      if (cells.length !== headers.length || cells.some(c=>c.colSpan>1 || c.rowSpan>1)) return '';
      const selected = all(main,'[role="tab"][aria-selected="true"]');
      const label = track === null ? only(selected) : cells[track];
      if (!label) return '';
      candidates.push({track:text(label), build:text(cells[build]), status:text(cells[status])});
    }
  }
  const result = only(candidates);
  if (!result || !/^\d+$/.test(result.build) || result.track.length>100 || result.status.length>80) return '';
  return JSON.stringify({...result,url:location.origin+location.pathname});
})()"""


def active_release():
    # Bind the result to the same tab and URL before and after execution.
    script = """
    const chrome = Application('Google Chrome');
    if (!chrome.running()) throw Error();
    const tab = chrome.windows[0].activeTab;
    const id = tab.id(), url = tab.url();
    if (!url.startsWith('https://play.google.com/console/')) throw Error();
    const data = tab.execute({javascript: %s});
    if (tab.id() !== id || tab.url() !== url) throw Error();
    data;
    """ % json.dumps(EXTRACT)
    try:
        raw = subprocess.run(['/usr/bin/osascript', '-l', 'JavaScript', '-'], input=script, text=True,
                             capture_output=True, timeout=10, check=True).stdout
        row = json.loads(raw)
        if isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k] for k in ('url', 'track', 'build', 'status')):
            return row
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    raise ValueError("Chromeで対象リリースを1件だけ表示し、画面の読み取り権限と表示項目を確認して再照合してください。")


TRACKS = {"Internal testing": "qa", "内部テスト": "qa", "Closed testing": "alpha", "クローズド テスト": "alpha",
          "クローズドテスト": "alpha", "Production": "production", "製品版": "production"}
STATES = {"Draft": "draft", "下書き": "draft", "In review": "in_review", "審査中": "in_review",
          "Ready to publish": "approved", "公開準備完了": "approved", "Published": "published",
          "公開済み": "published", "Rejected": "rejected", "不承認": "rejected"}


def verify(target, release, source, state, build, version):
    row = active_release()
    reference = console_source(row["url"], target, app_required=True)
    if reference != source:
        raise ValueError("指定URLとChromeの対象画面が異なります。対象アプリの画面を再確認してください。")
    track = play_track_name(release)
    if TRACKS.get(row["track"], row["track"]) != track:
        raise ValueError("トラックが一致しません。対象トラックを開いて再照合してください。")
    if row["build"] != release["build"] or build != row["build"] or version != release["version"]:
        raise ValueError("版・ビルドが一致しません。対象リリースを開いて再照合してください。")
    observed = STATES.get(row["status"])
    if not observed or release_state("android", observed) != release_state("android", state):
        raise ValueError("配信状態を照合できません。対象リリースの状態を確認してください。")
    return {"source": "play_screen", "reference": reference, "outcome": "observed", "state": release_state("android", observed),
            "play_track": track, "build": row["build"], "version": version}
