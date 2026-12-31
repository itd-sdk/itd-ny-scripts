from asyncio import run
from json import dumps, loads
from time import sleep

from requests import post
from websockets import InvalidStatus, Origin, connect

from solver import is_lucky, solve

access = "eyJhbGciOiJFZERTQSIsImtpZCI6Imw3azBzcUJSYWVmRVE2V2JiWkhPWVNiZV9SWDRIWDh1MkxXWV9qVnJWVHciLCJ0eXAiOiJKV1QifQ.eyJyb2xlcyI6WyJ1c2VyIl0sInNpZCI6IjU2YWVjOGYwLWUwODMtNDgyMS1hYTVhLTY1ODEwNTZkM2FiYiIsImlzQWN0aXZlIjp0cnVlLCJzdWIiOiIyZGRjMTQ2MC1iZGYyLTRlNWQtODJmNC0wZWNhMDE4NmJjOTEiLCJpYXQiOjE3OTg3MzcwMzQsImlzcyI6ImF1dGgtc2VydmljZSIsImV4cCI6MTc5ODczNzkzNCwianRpIjoiNDZjY2I3ZDAtN2RkNy00MGNiLWEzMDUtYzY1Y2YwYjE2YWU0In0.w3lIMxg2tDbRCIMjSQbCU-6p4juUlFyE6m3GZvFwrB9ZWScv9Qf3PnZ_UXZuVvv4_InkpurSRh9oSbHNTAXXDQ"


async def main(ticket):
    print("connect ws")
    async with connect(
        "wss://xn--d1ah4a.com/newyear/ws",
        origin=Origin("https://xn--d1ah4a.com"),
        user_agent_header="Mozilla/5.0 (X11; Linux x86_64; rv:153.0) Gecko/20100101 Firefox/153.0",
        additional_headers={
            "Authorization": f"Bearer {access}",
            "Accept": "*/*",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Cookie": "__Host-awards_sid=4dc70c35fa468e185274075be10620e6673349b566357637a91bf8ea0bfe5fcf; is_auth=1; __js_p_=440,1800,0,0,0; __Host-itd-awards-owner=c331efbfde6d9e0acc79c451987dfe0353d38def2446d6b9825a5b303b62f567"
        }
    ) as ws:
        print("connected")
        await ws.send(
            dumps(
                {
                    "t": "hello",
                    "name": "Игрок",
                    "look": {
                        "body": "girl",
                        "hat": "pompom",
                        "coat": "#d8404a",
                        "scarf": "#ffcf4d"
                    },
                    "itdId": None,
                    "motion": 3,
                    "token": ticket
                }
            )
        )
        await ws.recv()
        for i in ("itdMe", "itdFriends", "itdNotifications", "rooms"):
            print("larp", i)
            await ws.send(dumps({"t": i}))
            print(await ws.recv())

        sleep(5)
        await ws.send(dumps({"t": "gameStart", "game": "kurant"}))
        seed = loads(await ws.recv())["seed"]
        print("seed", seed)
        if not is_lucky(seed):
            print("seed not lucky")
            await ws.close()
            quit()
        sleep(43.7)  # имитация бурной деятельности
        print("submit")
        await ws.send(
            dumps(
                {
                    "t": "gameSubmit",
                    "game": "kurant",
                    "seed": seed,
                    "inputs": str(solve(seed))
                    # "score": 19540
                }
            )
        )
        print("res", await ws.recv())
        await ws.close()


print("get ticket")
ticket = post(
    "https://xn--d1ah4a.com/newyear/api/ticket",
    headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:153.0) Gecko/20100101 Firefox/153.0",
        "Authorization": f"Bearer {access}",
        "Accept": "*/*",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Cookie": "__Host-awards_sid=4dc70c35fa468e185274075be10620e6673349b566357637a91bf8ea0bfe5fcf; is_auth=1; __js_p_=440,1800,0,0,0; __Host-itd-awards-owner=c331efbfde6d9e0acc79c451987dfe0353d38def2446d6b9825a5b303b62f567",
        "Host": "xn--d1ah4a.com",
        "Origin": "https://xn--d1ah4a.com"
    }
).json()["token"]
print("ticket", ticket)

try:
    run(main(ticket))
except InvalidStatus as e:
    r = e.response
    print(r.status_code, dict(r.headers))
    print(r.body[:500])
