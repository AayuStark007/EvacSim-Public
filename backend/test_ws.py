import asyncio, json, websockets

async def main():
    async with websockets.connect("ws://localhost:8000/ws") as ws:
        # Start a scenario
        await ws.send(json.dumps({
            "type": "start_simulation",
            "data": {"scenarioId": "exit_collapse"}
        }))

        # Read 200 state updates
        for i in range(200):
            raw = await ws.recv()
            msg = json.loads(raw)
            if msg["type"] == "state_update":
                m = msg["data"]["metrics"]
                print(f"tick {msg['data']['tick']}: active={m['active']} evacuated={m['evacuated']}")

        # Inject a fire
        await ws.send(json.dumps({
            "type": "inject_obstacle",
            "data": {"position": {"x": 40, "y": 30}, "obstacleType": "fire"}
        }))

        # Read 200 more
        for i in range(200):
            raw = await ws.recv()
            msg = json.loads(raw)
            if msg["type"] == "state_update":
                m = msg["data"]["metrics"]
                print(f"tick {msg['data']['tick']}: active={m['active']} evacuated={m['evacuated']}")

        # Pause
        await ws.send(json.dumps({"type": "pause_simulation"}))
        print("Paused.")

asyncio.run(main())
