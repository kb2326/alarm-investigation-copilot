"""Run the simulator: python -m alarm_api_simulator"""

import uvicorn

from .app import create_app


def main() -> None:
    # log_config=None: uvicorn keeps the JSON logging that create_app configured.
    uvicorn.run(create_app(), host="0.0.0.0", port=8000, log_config=None)  # noqa: S104 - container service


if __name__ == "__main__":
    main()
