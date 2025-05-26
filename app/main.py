from app import create_app

app = create_app()

if __name__ == '__main__':
    app.run(
        host=app.config['HOST_HTTP'],
        port=app.config['PORT_HTTP'],
        debug=app.config['DEBUG'],
        use_reloader=True
    )
    
# run: python -m app.main at the root of the project