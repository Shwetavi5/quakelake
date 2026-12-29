"""Delete everything this project created in AWS, including the data."""

import argparse

import boto3
from botocore.exceptions import ClientError

STACK = "quakelake"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", help="default: the region in your AWS profile")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    region = session.region_name
    if not region:
        raise SystemExit("No region set. Add --region, for example --region us-east-2")
    account = session.client("sts").get_caller_identity()["Account"]
    data_bucket = f"{STACK}-data-{account}-{region}"
    code_bucket = f"{STACK}-code-{account}-{region}"

    print(f"This permanently deletes the stack '{STACK}' and these buckets with their files:")
    print(f"  {data_bucket}\n  {code_bucket}")
    if input(f"Type {STACK} to continue: ").strip() != STACK:
        raise SystemExit("Nothing was deleted")

    s3 = session.resource("s3")
    for name in (data_bucket, code_bucket):
        try:
            s3.Bucket(name).objects.all().delete()
        except ClientError as error:
            if error.response["Error"]["Code"] != "NoSuchBucket":
                raise
    cfn = session.client("cloudformation")
    cfn.delete_stack(StackName=STACK)
    cfn.get_waiter("stack_delete_complete").wait(StackName=STACK)
    try:
        s3.Bucket(code_bucket).delete()
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchBucket":
            raise
    print("Everything was deleted")


if __name__ == "__main__":
    main()
