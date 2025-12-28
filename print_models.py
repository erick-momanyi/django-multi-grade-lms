import os

APPS_DIR = os.path.join(os.path.dirname(__file__), 'apps')
OUTPUT_FILE = 'models.txt'

def print_models_files(apps_dir, output_file):
    with open(output_file, 'w', encoding='utf-8') as out:
        for root, dirs, files in os.walk(apps_dir):
            for file in files:
                if file == 'models.py':
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path, os.path.dirname(__file__))
                    out.write(f"\n{'='*80}\n{rel_path}\n{'='*80}\n")
                    with open(file_path, 'r', encoding='utf-8') as f:
                        out.write(f.read())
                        out.write('\n')

if __name__ == '__main__':
    print_models_files(APPS_DIR, OUTPUT_FILE)