import asyncio

from app.services.ai.llm_service import generate_response


async def main():
    result = await generate_response(
        "Explain what a Python dependency is in two simple sentences."
    )

    print("\nGroq response:")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())