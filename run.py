from app import create_app, db
from flask_migrate import Migrate

#This is the main page for the backend thus execute the command python run.py in the terminal to get the backend running

app = create_app()
application = app 
migrate = Migrate(app, db)

#this has to be removed before render deployment
#if __name__=="__main__":
#    app.run(debug=False,port=5000, host= '0.0.0.0')