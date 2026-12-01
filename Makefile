.PHONY: up down test verify run

# One documented command brings the whole thing up.
up:
	docker compose up --build -d

down:
	docker compose down

# No dependencies to install (stdlib only). Tests use unittest.
test:
	PRICE_URL= python3 -m unittest discover -s tests -v

# Run without Docker (also works on a plain machine).
run:
	PORT=8000 KUBER_DB=./data/kuber.db python3 -m app.main

verify:
	bash verify.sh
