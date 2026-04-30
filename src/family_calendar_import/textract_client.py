from __future__ import annotations

import boto3
from botocore.client import BaseClient


class TextractClient:
    def __init__(self, textract: BaseClient | None = None) -> None:
        self.client = textract or boto3.client("textract")

    def analyze_document(self, bucket: str, key: str) -> dict:
        response = self.client.analyze_document(  # type: ignore[attr-defined]
            Document={"S3Object": {"Bucket": bucket, "Name": key}},
            FeatureTypes=["TABLES", "FORMS"],
        )
        return response
