
import boto3

client = boto3.client("logs", region_name="ap-south-1")

log_group = "/aws/lambda/PDFQuizGenerationWorker"

streams = client.describe_log_streams(
    logGroupName=log_group,
    orderBy="LastEventTime",
    descending=True,
    limit=3
)

for stream in streams["logStreams"]:
    name = stream["logStreamName"]

    response = client.get_log_events(
        logGroupName=log_group,
        logStreamName=name,
        startFromHead=True
    )

    for event in response["events"]:
        message = event["message"].strip()

        if any(word in message for word in [
            "Processing PDF",
            "Extracted",
            "Quiz generated",
            "Quiz generation failed",
            "ERROR",
            "REPORT"
        ]):
            print(message)
