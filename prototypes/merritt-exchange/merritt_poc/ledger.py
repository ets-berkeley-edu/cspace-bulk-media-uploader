"""The ledger: one entry per image, and every message Merritt sent, exactly as received.

An image's state:
  WAITING     to be submitted (or submitted again: Merritt was down, or someone asked)
  SUBMITTING  claimed by the worker; saved before the request, so a crash or an early callback is never lost
  SUBMITTED   Merritt has it, or may have it (the answer to the request was lost)
  CONFIRMED   Merritt sent COMPLETED with an ARK. Final: nothing changes it afterward
  FAILED      Merritt sent FAILED
  HELD        not submitted, and needs a person (the TIFF is missing, or Merritt refused the request)
`overdueSince` marks a submitted image that Merritt hasn't confirmed in time.
"""
import hashlib
import re
from datetime import datetime

from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from .local import now

# The name is Merritt's localID and the only thing that ties a callback to an image. Merritt joins several local IDs
# with ";", and a manifest separates its columns with "|", so a name can hold neither.
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}")
NOT_ACCEPTED = "not accepted"


def was_submitted(entry: dict) -> bool:
    """Whether Merritt may have this image: any attempt it didn't clearly turn away."""
    return any(a["outcome"] != NOT_ACCEPTED for a in entry["attempts"])


class Ledger:
    def __init__(self, dynamodb):
        self.images = dynamodb.Table("archive_images")
        self.messages = dynamodb.Table("archive_messages")
        self._dynamodb = dynamodb

    def create_tables(self) -> None:
        for table, key in ((self.images, "image"), (self.messages, "id")):
            self._dynamodb.create_table(
                TableName=table.name, BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": key, "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"}])

    @staticmethod
    def _scan(table, **kwargs) -> list[dict]:
        items, page = [], table.scan(ConsistentRead=True, **kwargs)
        while True:
            items += page["Items"]
            if "LastEvaluatedKey" not in page:
                return items
            page = table.scan(ConsistentRead=True, ExclusiveStartKey=page["LastEvaluatedKey"], **kwargs)

    # ---- images ------------------------------------------------------------------------------------------------
    def check_new(self, image: str) -> None:
        if not IMAGE_NAME.fullmatch(image):
            raise ValueError(f"not a usable image name: {image!r}")
        if self.get(image):
            raise ValueError(f"already in the ledger: {image}")

    def add(self, image: str, key: str, sha256: str, size: int, title: str = "") -> None:
        self.images.put_item(ConditionExpression=Attr("image").not_exists(), Item={
            "image": image, "key": key, "sha256": sha256, "size": size, "title": title, "state": "WAITING",
            "attempts": [], "failedJobs": [], "refusals": 0, "note": "", "addedAt": now().isoformat()})

    def get(self, image: str) -> dict | None:
        return self.images.get_item(Key={"image": image}, ConsistentRead=True).get("Item")

    def all(self, *states: str) -> list[dict]:
        entries = self._scan(self.images, **({"FilterExpression": Attr("state").is_in(states)} if states else {}))
        return sorted(entries, key=lambda e: e["image"])

    def update(self, image: str, only_if, remove: tuple = (), **values) -> bool:
        """Change an entry only if `only_if` still holds, so two processes can't undo each other. True if it did."""
        names = {f"#{k}": k for k in (*values, *remove)}
        expression = "SET " + ", ".join(f"#{k} = :{k}" for k in values)
        if remove:
            expression += " REMOVE " + ", ".join(f"#{k}" for k in remove)
        try:
            self.images.update_item(
                Key={"image": image}, UpdateExpression=expression, ExpressionAttributeNames=names,
                ExpressionAttributeValues={f":{k}": v for k, v in values.items()},
                ConditionExpression=Attr("image").exists() & only_if)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def set_attempt(self, image: str, number: int, **values) -> None:
        """Fill in how attempt `number` went. Kept whatever the image's state: a callback may already have come."""
        self.images.update_item(
            Key={"image": image},
            UpdateExpression="SET " + ", ".join(f"attempts[{number}].#{k} = :{k}" for k in values),
            ExpressionAttributeNames={f"#{k}": k for k in values},
            ExpressionAttributeValues={f":{k}": v for k, v in values.items()})

    # ---- messages ----------------------------------------------------------------------------------------------
    def save_message(self, job_id: str, body: bytes, content_type: str, at: datetime | None = None) -> str:
        """Keep a message exactly as received. The same message again only raises its count."""
        message_id = hashlib.sha256(job_id.encode() + b"\0" + body).hexdigest()
        self.messages.update_item(
            Key={"id": message_id},
            UpdateExpression="SET jobId = :j, body = :b, contentType = :c, receivedAt = if_not_exists(receivedAt, :t) "
                             "ADD timesReceived :one",
            ExpressionAttributeValues={":j": job_id, ":b": body, ":c": content_type, ":one": 1,
                                       ":t": (at or now()).isoformat()})
        return message_id

    def all_messages(self, unprocessed: bool = False) -> list[dict]:
        kwargs = {"FilterExpression": Attr("result").not_exists()} if unprocessed else {}
        return sorted(self._scan(self.messages, **kwargs), key=lambda m: m["receivedAt"])

    def set_result(self, message_id: str, result: str, image: str = "") -> None:
        self.messages.update_item(
            Key={"id": message_id}, UpdateExpression="SET #r = :r, image = :i, processedAt = :t",
            ExpressionAttributeNames={"#r": "result"},
            ExpressionAttributeValues={":r": result, ":i": image, ":t": now().isoformat()})
