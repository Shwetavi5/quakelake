"""Build the Lambda package and create or update the stack.

python scripts/deploy.py --email you@example.com
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
STACK = "quakelake"
LAMBDA_LIMIT_BYTES = 250 * 1024 * 1024


def code_key() -> str:
    """A name that changes only when the code or its dependencies change."""
    digest = hashlib.sha256()
    for path in [ROOT / "requirements.txt", *sorted((ROOT / "quakelake").glob("*.py"))]:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return f"lambda/{digest.hexdigest()[:16]}.zip"


def build_zip(workdir: Path) -> Path:
    package = workdir / "package"
    # Lambda runs Linux, so ask pip for Linux wheels whatever this computer runs.
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet",
            "--target", str(package),
            "--platform", "manylinux_2_28_x86_64",
            "--platform", "manylinux2014_x86_64",
            "--python-version", "3.13",
            "--implementation", "cp",
            "--only-binary=:all:",
            "-r", str(ROOT / "requirements.txt"),
        ],
        check=True,
    )  # fmt: skip
    for unused in ("include", "tests"):
        shutil.rmtree(package / "pyarrow" / unused, ignore_errors=True)
    shutil.copytree(
        ROOT / "quakelake",
        package / "quakelake",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    size = sum(p.stat().st_size for p in package.rglob("*") if p.is_file())
    if size > LAMBDA_LIMIT_BYTES:
        raise SystemExit(f"Package is {size / 1e6:.0f} MB, over Lambda's 250 MB limit")
    return Path(shutil.make_archive(str(workdir / "lambda"), "zip", package))


def ensure_code_bucket(session) -> str:
    account = session.client("sts").get_caller_identity()["Account"]
    region = session.region_name
    bucket = f"{STACK}-code-{account}-{region}"
    s3 = session.client("s3")
    try:
        s3.head_bucket(Bucket=bucket, ExpectedBucketOwner=account)
    except ClientError as error:
        if error.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
            raise
        # us-east-1 is the one region that must not be named here.
        extra = (
            {}
            if region == "us-east-1"
            else {"CreateBucketConfiguration": {"LocationConstraint": region}}
        )
        s3.create_bucket(Bucket=bucket, **extra)
    return bucket


def upload_code(session, bucket: str) -> str:
    key = code_key()
    s3 = session.client("s3")
    if s3.list_objects_v2(Bucket=bucket, Prefix=key).get("KeyCount"):
        print("Code unchanged, reusing the uploaded package")
        return key
    print("Building the Lambda package...")
    with tempfile.TemporaryDirectory() as folder:
        s3.upload_file(str(build_zip(Path(folder))), bucket, key)
    return key


def deploy_stack(session, parameters: dict) -> dict:
    cfn = session.client("cloudformation")
    request = {
        "StackName": STACK,
        "TemplateBody": (ROOT / "infra" / "template.yaml").read_text(encoding="utf-8"),
        "Parameters": [{"ParameterKey": k, "ParameterValue": v} for k, v in parameters.items()],
        "Capabilities": ["CAPABILITY_IAM"],
    }
    try:
        cfn.describe_stacks(StackName=STACK)
        exists = True
    except ClientError as error:
        if "does not exist" not in str(error):
            raise
        exists = False
    try:
        (cfn.update_stack if exists else cfn.create_stack)(**request)
        print("Updating the stack..." if exists else "Creating the stack...")
        cfn.get_waiter("stack_update_complete" if exists else "stack_create_complete").wait(
            StackName=STACK
        )
    except ClientError as error:
        if "No updates are to be performed" not in str(error):
            raise
        print("Stack already up to date")
    outputs = cfn.describe_stacks(StackName=STACK)["Stacks"][0].get("Outputs", [])
    return {o["OutputKey"]: o["OutputValue"] for o in outputs}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True, help="for failure and budget alerts")
    parser.add_argument("--region", help="default: the region in your AWS profile")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    if not session.region_name:
        raise SystemExit("No region set. Add --region, for example --region us-east-2")
    bucket = ensure_code_bucket(session)
    key = upload_code(session, bucket)
    outputs = deploy_stack(
        session, {"CodeBucket": bucket, "CodeKey": key, "AlertEmail": args.email}
    )
    print("\nDeployed:")
    for name, value in outputs.items():
        print(f"  {name}: {value}")
    print("\nConfirm the alert subscription email from AWS, then load history with:")
    print(
        "  python -m quakelake.cli --start 2026-01-01 --end 2026-11-30 "
        f"--target s3://{outputs['DataBucketName']}"
    )


if __name__ == "__main__":
    main()
