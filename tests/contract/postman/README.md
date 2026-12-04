# Postman contract collections

These are copies of the three Postman collections supplied with the assignment. CI replays them with
newman against the Alarm API simulator to prove the simulator matches the contract (SIM-05,
SIM-07; see DD-05).

```bash
newman run tests/contract/postman/Alarm-API-Simulator.postman_collection.json
newman run tests/contract/postman/Alarm-API-Chaining.postman_collection.json
newman run tests/contract/postman/Alarm-API-Scenarios.postman_collection.json
```

Don't edit these files. If the simulator fails a check, fix the simulator.
