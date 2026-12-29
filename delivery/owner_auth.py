"""The only bridge to macOS owner authentication. No caller-supplied verdicts or helper paths."""
import base64
import binascii
import json
import os
from pathlib import Path
import subprocess
import sys

from ledger import fingerprint, now

RENEW = "保存した承認の本人確認を検証できません。同じMacで確認票を開き直し、本人が再承認してください。"
UNAVAILABLE = "本人確認にはMacのTouch IDまたはログインパスワードが必要です。Macで対象を確認し直してください。"
DENIED = "本人確認を完了できませんでした。承認を記録せず、送信も行いません。"


def _native(request):
    if sys.platform != "darwin":
        raise ValueError(UNAVAILABLE)
    import pwd
    folder = Path(__file__).resolve().parent
    if folder.parent.name == "LaunchTowerTools" and folder.parent.parent.name == "Resources":
        command = [str(folder.parents[2] / "MacOS" / "LaunchTowerOwner")]
    else:
        command = ["/usr/bin/swift", str(folder / "owner_presence.swift")]
    # Do not forward credentials, developer tools overrides or injected libraries to the helper.
    env = {"HOME": pwd.getpwuid(os.getuid()).pw_dir, "PATH": "/usr/bin:/bin", "LANG": "ja_JP.UTF-8"}
    try:
        result = subprocess.run(command, input=json.dumps(request).encode(), capture_output=True,
                                cwd="/", env=env, timeout=100, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("本人確認が時間切れになりました。承認・送信していません。") from None
    except OSError:
        raise ValueError(UNAVAILABLE) from None
    if result.returncode == 3:
        raise ValueError(UNAVAILABLE)
    if result.returncode == 4:
        raise ValueError("このMacのSecure Enclaveで承認を保存できません。承認・送信していません。")
    if result.returncode != 0:
        raise ValueError(DENIED)
    try:
        return result.stdout.decode("ascii").strip()
    except UnicodeError:
        raise ValueError(DENIED) from None


def _request(purpose, subject, scope, stamp, automatic):
    # Show the same short reference as the packet. Sign the full scope, including the risk
    # rationale, evidence and grant time even where the preview predates those fields.
    if purpose == "standing":
        reference = fingerprint([scope["id"], scope["statement"], scope["terms"]])
    elif purpose == "risk":
        reference = scope["owner_confirm"]
    else:
        reference = scope
    return {"purpose": purpose, "subject": subject, "scope": fingerprint(scope),
            "reference": reference, "stamp": stamp, "automatic": automatic}


def _signature(value):
    try:
        return isinstance(value, str) and len(value) == 88 and len(base64.b64decode(value, validate=True)) == 64
    except (ValueError, binascii.Error):
        return False


def authorize(purpose, subject, scope, *, automatic=False):
    """Direct API actions are never converted into reusable authorizations."""
    stamp = now()
    request = _request(purpose, subject, scope, stamp, automatic)
    result = _native(request)
    if purpose in ("submit", "publish"):
        if result != "authorized":
            raise ValueError(DENIED)
        return {"at": stamp, "purpose": purpose}
    if not _signature(result):
        raise ValueError(DENIED)
    return {"at": stamp, "purpose": purpose, "signature": result}


def valid(proof, purpose, subject, scope, *, automatic=False):
    """Reconstruct the exact message from current inputs. Verification cannot display an auth prompt."""
    if (not isinstance(proof, dict) or proof.get("purpose") != purpose
            or not isinstance(proof.get("at"), str) or not _signature(proof.get("signature"))):
        return False
    request = _request(purpose, subject, scope, proof["at"], automatic)
    try:
        return _native({**request, "verify": proof["signature"]}) == "verified"
    except ValueError:
        return False
