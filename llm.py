# azure_llm_client.py

import os
import base64
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
import time

load_dotenv()


class AzureLLMClient:
    def __init__(self):
        self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.deployment = os.getenv("AZURE_DEPLOYMENT_NAME")
        self.api_version = os.getenv("AZURE_OPENAI_API_VERSION")

        self.tenant_id = os.getenv("AZURE_TENANT_ID")
        self.client_id = os.getenv("AZURE_CLIENT_ID")
        self.client_secret = os.getenv("AZURE_CLIENT_SECRET")

        self._access_token = None
        self._token_expiry = datetime.now()

    # -----------------------------
    # TOKEN GENERATION
    # -----------------------------
    def _get_access_token(self):

        if self._access_token and datetime.now() < self._token_expiry:
            return self._access_token

        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"

        payload = {
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scope": "https://cognitiveservices.azure.com/.default"
        }

        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        response = requests.post(token_url, data=payload, headers=headers)
        response.raise_for_status()

        token_data = response.json()

        self._access_token = token_data["access_token"]
        expires_in = token_data["expires_in"]

        self._token_expiry = datetime.utcnow() + timedelta(seconds=int(expires_in) - 60)

        return self._access_token

    # -----------------------------
    # TEXT COMPLETION
    # -----------------------------

    def chat_completion(self, messages, temperature=0.1, max_tokens=800):
        access_token = self._get_access_token()

        url = f"{self.endpoint}openai/deployments/{self.deployment}/chat/completions?api-version={self.api_version}"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        for attempt in range(5):
            response = requests.post(url, headers=headers, json=payload)

            if response.status_code == 429:
                wait_time = 2 ** attempt
                print(f"Rate limited. Retrying in {wait_time} sec...")
                time.sleep(wait_time)
                continue

            response.raise_for_status()
            return response.json()

        raise Exception("Max retries exceeded due to rate limiting.")





    # def chat_completion(self, messages, temperature=0.2, max_tokens=800):
    #     access_token = self._get_access_token()

    #     url = f"{self.endpoint}openai/deployments/{self.deployment}/chat/completions?api-version={self.api_version}"

    #     headers = {
    #         "Authorization": f"Bearer {access_token}",
    #         "Content-Type": "application/json"
    #     }

    #     payload = {
    #         "messages": messages,
    #         "temperature": temperature,
    #         "max_tokens": max_tokens
    #     }

    #     response = requests.post(url, headers=headers, json=payload)
    #     response.raise_for_status()

    #     return response.json()   

    # -----------------------------
    # IMAGE + TEXT (VISION)
    # -----------------------------
    def analyze_image(self, image_bytes: bytes, prompt: str):

        base64_image = base64.b64encode(image_bytes).decode("utf-8")

        # messages = [{
        #     "role": "user",
        #     "content": [
        #         {"type": "text", "text": prompt},
        #         {
        #             "type": "image_url",
        #             "image_url": {
        #                 "url": f"data:image/png;base64,{base64_image}"
        #             }
        #         }
        #     ]
        # }]


        messages = [{
            "role": "user",
            "content": "what is youe name ? "
        }]
        return self.chat_completion(messages, temperature=0.2, max_tokens=400)