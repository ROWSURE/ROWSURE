"""Check local credentials without returning tokens, identifiers or private notebook names."""

import argparse
import subprocess
import sys


def kaggle_ready():
    try:
        result = subprocess.run(
            [sys.executable, "-m", "kaggle", "kernels", "list", "--mine"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=40,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def hf_status():
    try:
        from huggingface_hub import HfApi, get_token

        token = get_token()
        if not token:
            return "sign-in required"
        api = HfApi(token=token)
        api.whoami()
    except Exception:
        return "identity unverified"
    try:
        api.auth_check(repo_id="bharatgenai/Patram1.5-7B", repo_type="model")
        api.model_info(
            "bharatgenai/Patram1.5-7B", revision="02bef1fe7f87ee19288aacca852a7314567e3d96"
        )
        return "verified"
    except Exception:
        return "signed in, model access unverified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--login",
        action="store_true",
        help="Open official interactive sign-ins for missing credentials.",
    )
    args = parser.parse_args()
    hf = hf_status()
    if args.login and hf == "sign-in required":
        subprocess.run(
            [sys.executable, "-m", "huggingface_hub.cli.hf", "auth", "login"], check=False
        )
        hf = hf_status()
    print("Hugging Face / Patram", hf, flush=True)
    kg = kaggle_ready()
    if args.login and not kg:
        subprocess.run([sys.executable, "-m", "kaggle", "auth", "login"], check=False)
        kg = kaggle_ready()
    print("Kaggle API", "verified" if kg else "unverified")
    print("Check HF_TOKEN separately in the private Kaggle notebook using access_check.ipynb.")
    return 0 if hf == "verified" and kg else 1


if __name__ == "__main__":
    sys.exit(main())
