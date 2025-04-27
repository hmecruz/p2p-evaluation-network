from app import create_app

app = create_app()

if __name__ == '__main__':
    # Start the Flask-SocketIO server.
    app.run(
        host=app.config['HOST'],
        port=int(app.config['PORT']),
        debug=True
    )

# run: python -m app.main at the root of the project