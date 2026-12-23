"""In-memory stand-in for the boto3 S3 client."""

from botocore.exceptions import ClientError


class FakeS3Client:
    """Supports only the two calls that the backend's IAM user may make."""

    def __init__(self) -> None:
        self.objects: dict[str, dict] = {}
        self.fail_put = False
        self.fail_delete = False

    def put_object(self, *, Bucket: str, Key: str, **params) -> None:
        assert Bucket == "test-bucket"
        if self.fail_put:
            raise ClientError({"Error": {"Code": "AccessDenied"}}, "PutObject")
        self.objects[Key] = params

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        assert Bucket == "test-bucket"
        if self.fail_delete:
            raise ClientError({"Error": {"Code": "SlowDown"}}, "DeleteObject")
        self.objects.pop(Key, None)
