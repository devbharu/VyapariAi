from vyapari.api import create_app
from vyapari.config import Settings

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=6001, debug=False)
