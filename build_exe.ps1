python -m pip install -r requirements.txt
python -m pip install pyinstaller==6.7.0
pyinstaller --onefile --name insiders-checker -m insiders_checker.cli
