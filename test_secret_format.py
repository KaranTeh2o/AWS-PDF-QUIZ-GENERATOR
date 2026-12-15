
import json
import boto3

with open("config/settings.json", "r", encoding="utf-8") as file:
    config = json.load(file)

client = boto3.client("secretsmanager", region_name="ap-south-1")

response = client.get_secret_value(
    SecretId=config["secret_name"]
)

secret = response["SecretString"]

print("Secret format:")

try:
    data = json.loads(secret)

    if isinstance(data, dict):
        print("Format: JSON object")
        print("Available keys:", list(data.keys()))
        print(
            "Value types:",
            {key: type(value).__name__ for key, value in data.items()}
        )
    else:
        print("Format:", type(data).__name__)

except json.JSONDecodeError:
    print("Format: Plain text")
    print("Secret length:", len(secret))
