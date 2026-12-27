from contextlib import contextmanager

import boto3
from moto import mock_aws


@contextmanager
def mock_s3_storage(region="ap-south-1"):
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name=region,
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
            aws_session_token="testing",
        )

        bucket = "documind-local-documents"

        options = {"Bucket": bucket}

        if region != "us-east-1":
            options["CreateBucketConfiguration"] = {
                "LocationConstraint": region
            }

        client.create_bucket(**options)

        yield MockS3Storage(client, bucket)


class MockS3Storage:

    def __init__(self, client, bucket):
        self.client = client
        self.bucket = bucket

    def upload(self, key, content):
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
        )

        return {
            "bucket": self.bucket,
            "key": key,
            "size": len(content),
            "mode": "mock",
        }

    def download(self, key):
        response = self.client.get_object(
            Bucket=self.bucket,
            Key=key,
        )

        return response["Body"].read()

    def list_documents(self):
        response = self.client.list_objects_v2(
            Bucket=self.bucket
        )

        return [
            item["Key"]
            for item in response.get("Contents", [])
        ]


class MockTextract:

    def extract_text(self, fixture_text):
        if not isinstance(fixture_text, str):
            raise TypeError("Expected a text fixture")

        lines = [
            line.strip()
            for line in fixture_text.splitlines()
            if line.strip()
        ]

        return {
            "provider": "textract",
            "mode": "mock",
            "simulated": True,
            "text": "\n".join(lines),
            "line_count": len(lines),
            "blocks": [
                {
                    "BlockType": "LINE",
                    "Text": line,
                }
                for line in lines
            ],
        }


class MockBedrock:

    def generate(self, prompt, context=""):
        if not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        answer = (
            "SIMULATED RESPONSE: "
            + context[:500]
            if context
            else "SIMULATED RESPONSE: No context supplied."
        )

        return {
            "provider": "bedrock",
            "mode": "mock",
            "simulated": True,
            "model_id": "mock-bedrock-local",
            "answer": answer,
        }


def provider_status():
    return {
        "mode": "mock",
        "s3": "moto",
        "textract": "simulated",
        "bedrock": "simulated",
        "live_aws_requests": False,
    }
