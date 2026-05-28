class Agent:
    async def run(self):
        return "running"

    def plan(self, task):
        return f"plan: {task}"


def fetch_data():
    return []