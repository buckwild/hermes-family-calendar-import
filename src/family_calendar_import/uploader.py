from __future__ import annotations

import mimetypes
import os
import pathlib
import uuid
from dataclasses import dataclass
from typing import Protocol

import boto3


@dataclass
class UploadResult:
    bucket: str
    key: str
    url: str


class S3Client(Protocol):
    def upload_file(self, Filename: str, Bucket: str, Key: str, ExtraArgs: dict | None = None) -> None:  # noqa: N803
        ...


class PhotoUploader:
    def __init__(self, bucket: str, s3_client: S3Client | None = None) -> None:
        self.bucket = bucket
        self.s3 = s3_client or boto3.client("s3")

    def upload(self, photo_path: str | os.PathLike[str]) -> UploadResult:
        path = pathlib.Path(photo_path)
        if not path.exists():
            raise FileNotFoundError(f"Photo not found: {path}")

        ext = path.suffix or mimetypes.guess_extension(mimetypes.guess_type(path.name)[0] or "") or ".jpg"
        key = f"calendar-photos/{uuid.uuid4()}{ext}"
        extra_args = {
            "ContentType": mimetypes.guess_type(path.name)[0] or "image/jpeg",
            "ACL": "bucket-owner-full-control",
        }

        self.s3.upload_file(str(path), Bucket=self.bucket, Key=key, ExtraArgs=extra_args)
        url = f"s3://{self.bucket}/{key}"
        return UploadResult(bucket=self.bucket, key=key, url=url)
