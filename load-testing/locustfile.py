import random

from locust import HttpUser, task, between


QUESTIONS = [
    "What risks does motor insurance cover?",
    "Does motor insurance cover flooding?",
    "What does travel insurance cover?",
    "Does travel insurance cover medical expenses?",
    "What is the price of Bitcoin today?",
]


class InsuranceUser(HttpUser):

    wait_time = between(1, 3)

    @task
    def ask_question(self):

        question = random.choice(QUESTIONS)

        with self.client.post(
            "/api/v1/query",
            json={"question": question},
            name="/api/v1/query",
            catch_response=True,
        ) as response:

            if response.status_code != 200:
                response.failure(
                    f"HTTP {response.status_code}"
                )
                return

            try:
                result = response.json()

                required_fields = {
                    "answer",
                    "abstained",
                    "citations",
                    "request_id",
                    "simulated",
                }

                if not required_fields.issubset(result):
                    response.failure(
                        "Invalid response schema"
                    )
                else:
                    response.success()

            except ValueError:
                response.failure(
                    "Invalid JSON response"
                )
