I have already done most of these, but this is in case you need them:
Also install sqlite
1. Install the necessary dependencies:
    pip install flask flask-sqlalchemy qrcode pillow python-dotenv flask-migrate

2. Initialize the database:
    python run.py db init
    python run.py db migrate
    python run.py db upgrade 
            OR 
    python -m flask db init
    python -m flask db migrate -m "Initial migration."
    python -m flask db upgrade

3. Run the server:
    python run.py

4. Test the Generation of QR codes using (you can change the number of QR codes in the data.json file):
    curl -X POST http://localhost:5000/generate-tickets -H "Content-Type: application/json" -d "@data.json"

5. Test the Redemption Process (this is while you still have only the backend running):
    curl -X POST http://localhost:5000/redeem-ticket -H "Content-Type: application/json" -d '{"ticket_id": "Copy an ticekt id and paste here"}'

6. Launch the frontend using Live Server and test but check that you local host port matches that one hardcoded in the redeem_ticket.html
