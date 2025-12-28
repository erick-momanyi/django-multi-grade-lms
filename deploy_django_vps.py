# Custom Python script to deploy Django website to VPS using uWSGI or Gunicorn
# Author: @george-oyosa
# Date: 2025-03-25
# Updated with HTML/TailwindCSS guide generator

import os

site_name = input("Site name: ") or "<site_name>"
output_file = f"deploy_{site_name}.txt"
html_output = f"deploy_{site_name}.html"

# defaults:
site_user = site_name.split('.')[0]
database_name = site_name.split('.')[0]
database_user = "<database_user>"
database_password = "<database_password>"
repository_name = site_name
github_username = "<github_username>"
github_access_token = ""

site_user = input(f"Enter site user (default: {site_user}): ") or site_user
app_socket = input("Enter app socket (default: 8000): ") or 8000
database_name = input(f"Enter database name (default: {database_name}): ") or database_name
database_user = input(f"Enter database user (default: {database_user}): ") or database_user
database_password = input(f"Enter password: (default: {database_password}): ") or database_password
repository_name = input(f"Repository name (default: {repository_name}): ") or repository_name
github_username = input(f"Enter GitHub username (default: {github_username}): ") or github_username
github_access_token = input(f"Enter GitHub access token (leave blank if public repository): ") or github_access_token

def apply_formatting(text, color_code, bold=False, underline=False, italic=False):
    formatting = color_code
    if bold:
        formatting += '\033[1m'
    if underline:
        formatting += '\033[4m'
    if italic:
        formatting += '\033[3m'
    return f"{formatting}{text}\033[0m"

def print_to_file(file, text):
    with open(file, 'a') as f:
        f.write(text + '\n')

def red(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[91m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def green(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[92m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def yellow(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[93m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def blue(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[94m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def magenta(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[95m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def cyan(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[96m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def white(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[97m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def black(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[90m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def limegreen(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[92m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

def orange(text, file=output_file, bold=False, underline=False, italic=False):
    formatted_text = apply_formatting(text, '\033[38;5;214m', bold, underline, italic)
    print(formatted_text)
    if file:
        print_to_file(file, text)

# Clear the output file if it exists
if os.path.exists(output_file):
    open(output_file, 'w').close()

# Generate HTML file with TailwindCSS
html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Django Deployment Guide - {site_name}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <script>
        tailwind.config = {{
            theme: {{
                extend: {{
                    colors: {{
                        primary: '#0ea5e9',
                        secondary: '#10b981',
                        dark: '#1e293b',
                        light: '#f8fafc',
                        accent: '#8b5cf6',
                        warning: '#f59e0b',
                        danger: '#ef4444',
                    }}
                }}
            }}
        }}
    </script>
    <style>
        .code-block {{
            background-color: #1e293b;
            border-radius: 0.5rem;
            padding: 1rem;
            margin: 1rem 0;
            overflow-x: auto;
            color: #f8fafc;
            font-family: monospace;
        }}
        .step-item {{
            border-left: 2px solid #0ea5e9;
            padding-left: 1.5rem;
            margin-bottom: 2rem;
            position: relative;
        }}
        .step-item::before {{
            content: '';
            position: absolute;
            width: 1rem;
            height: 1rem;
            border-radius: 50%;
            background-color: #0ea5e9;
            left: -0.5rem;
            top: 0;
        }}
        .tooltip {{
            position: relative;
            display: inline-block;
            cursor: pointer;
        }}
        .tooltip .tooltiptext {{
            visibility: hidden;
            width: 200px;
            background-color: #1e293b;
            color: #fff;
            text-align: center;
            border-radius: 6px;
            padding: 5px;
            position: absolute;
            z-index: 1;
            bottom: 125%;
            left: 50%;
            margin-left: -100px;
            opacity: 0;
            transition: opacity 0.3s;
        }}
        .tooltip:hover .tooltiptext {{
            visibility: visible;
            opacity: 1;
        }}
    </style>
</head>
<body class="bg-gradient-to-br from-slate-900 to-slate-800 text-light min-h-screen">
    <header class="bg-gradient-to-r from-primary to-accent py-8 px-6 shadow-lg">
        <div class="container mx-auto flex flex-col md:flex-row justify-between items-center">
            <div>
                <h1 class="text-4xl font-bold text-white mb-2">Django Deployment Guide</h1>
                <p class="text-white/80 text-xl">For {site_name}</p>
            </div>
            <div class="mt-4 md:mt-0 flex items-center">
                <div class="bg-white/10 backdrop-blur-sm p-3 rounded-lg flex items-center">
                    <i class="fas fa-server text-white mr-3"></i>
                    <div>
                        <p class="text-white text-sm">Deployment Configuration</p>
                        <p class="text-white font-bold">{site_user}@{site_name}</p>
                    </div>
                </div>
            </div>
        </div>
    </header>
    
    <nav class="bg-dark sticky top-0 z-10 shadow-md">
        <div class="container mx-auto px-6 py-3">
            <div class="flex justify-between items-center">
                <div class="flex space-x-4">
                    <a href="#prerequisites" class="text-white hover:text-primary transition">Prerequisites</a>
                    <a href="#database" class="text-white hover:text-primary transition">Database</a>
                    <a href="#deployment" class="text-white hover:text-primary transition">Deployment</a>
                    <a href="#testing" class="text-white hover:text-primary transition">Testing</a>
                </div>
                <button id="darkModeToggle" class="p-2 rounded-full bg-white/10 hover:bg-white/20 transition">
                    <i class="fas fa-moon text-white"></i>
                </button>
            </div>
        </div>
    </nav>
    
    <main class="container mx-auto px-6 py-10">
        <div class="bg-slate-800/50 backdrop-blur-sm rounded-xl p-6 shadow-xl mb-10">
            <h2 class="text-2xl font-bold text-primary mb-4 flex items-center">
                <i class="fas fa-info-circle mr-2"></i> Project Information
            </h2>
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">Site Name</p>
                    <p class="text-white font-semibold">{site_name}</p>
                </div>
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">User</p>
                    <p class="text-white font-semibold">{site_user}</p>
                </div>
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">App Socket</p>
                    <p class="text-white font-semibold">{app_socket}</p>
                </div>
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">Database Name</p>
                    <p class="text-white font-semibold">{database_name}</p>
                </div>
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">Database User</p>
                    <p class="text-white font-semibold">{database_user}</p>
                </div>
                <div class="bg-slate-700/50 p-4 rounded-lg">
                    <p class="text-gray-400 text-sm">Repository</p>
                    <p class="text-white font-semibold">{repository_name}</p>
                </div>
            </div>
        </div>
        
        <section id="prerequisites" class="mb-16">
            <div class="flex items-center mb-6">
                <div class="bg-primary p-3 rounded-full mr-4">
                    <i class="fas fa-check-circle text-white text-xl"></i>
                </div>
                <h2 class="text-3xl font-bold text-white">Prerequisites</h2>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-primary mb-2">DNS Configuration</h3>
                <p class="text-gray-300 mb-4">Ensure you have set up appropriate DNS records for the domain/site-name pointing back to the VPS.</p>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-primary mb-2">Server Updates</h3>
                <p class="text-gray-300 mb-4">Start by updating the server and installing required packages:</p>
                <div class="code-block">
                    <pre>sudo apt update
sudo apt install python3-venv python3-dev libpq-dev postgresql postgresql-contrib nginx curl</pre>
                </div>
            </div>
        </section>
        
        <section id="database" class="mb-16">
            <div class="flex items-center mb-6">
                <div class="bg-secondary p-3 rounded-full mr-4">
                    <i class="fas fa-database text-white text-xl"></i>
                </div>
                <h2 class="text-3xl font-bold text-white">PostgreSQL Database Setup</h2>
            </div>
            
            <div class="bg-yellow-600/20 border-l-4 border-yellow-600 p-4 rounded-r-lg mb-6">
                <p class="text-yellow-400"><i class="fas fa-exclamation-triangle mr-2"></i> Skip this section if you're not using PostgreSQL.</p>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-secondary mb-2">Create PostgreSQL Database</h3>
                <div class="code-block">
                    <pre>sudo -u postgres psql
CREATE DATABASE {database_name};
ALTER DATABASE {database_name} OWNER TO {database_user};
\\q</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-secondary mb-2">Configure Authentication</h3>
                <p class="text-gray-300 mb-4">Make the following change - add the user for the database with the appropriate authentication method:</p>
                <div class="code-block">
                    <pre>sudo nano /etc/postgresql/14/main/pg_hba.conf</pre>
                </div>
                <p class="text-gray-300 mb-2">Add this line:</p>
                <div class="code-block">
                    <pre>local   {database_name}    {database_name}                                  md5</pre>
                </div>
                <div class="code-block">
                    <pre>sudo systemctl restart postgresql</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-secondary mb-2">Test Database Connection</h3>
                <div class="code-block">
                    <pre>psql -d {database_name} -U {database_user}
\\q</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-secondary mb-2">Optional: Restore Existing Backup</h3>
                <div class="code-block">
                    <pre>psql -U {database_user} -W -d {database_name} -f (backup.sql file)</pre>
                </div>
            </div>
        </section>
        
        <section id="deployment" class="mb-16">
            <div class="flex items-center mb-6">
                <div class="bg-accent p-3 rounded-full mr-4">
                    <i class="fas fa-rocket text-white text-xl"></i>
                </div>
                <h2 class="text-3xl font-bold text-white">Project Deployment</h2>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-accent mb-2">User Setup</h3>
                <div class="code-block">
                    <pre>usermod -aG sudo {site_user}
su - {site_user}</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-accent mb-2">Clone Repository</h3>
                <div class="code-block">
                    <pre>cd htdocs
git clone https://{github_access_token}@github.com/{github_username}/{site_name}.git</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-accent mb-2">Virtual Environment Setup</h3>
                <div class="code-block">
                    <pre>cd
python3 -m venv vEnv
source vEnv/bin/activate
cd htdocs/{site_name}
pip3 install -r requirements.txt</pre>
                </div>
            </div>
            
            <div class="bg-slate-700 p-6 rounded-lg mb-8">
                <div class="flex mb-4">
                    <button class="tab-btn active py-2 px-4 rounded-t-lg bg-primary text-white" onclick="showTab('uwsgi')">uWSGI Setup</button>
                    <button class="tab-btn py-2 px-4 rounded-t-lg bg-slate-600 text-white ml-2" onclick="showTab('gunicorn')">Gunicorn Setup</button>
                </div>
                
                <div id="uwsgi" class="tab-content">
                    <h3 class="text-xl font-semibold text-primary mb-4">uWSGI Configuration</h3>
                    <div class="code-block">
                        <pre>sudo nano /etc/uwsgi/apps-enabled/{site_name}.ini</pre>
                    </div>
                    <p class="text-gray-300 mb-2">Add this configuration:</p>
                    <div class="code-block">
                        <pre>[uwsgi]
# Load Python 3 plugin
plugins = python3

# Set working directory and WSGI application module
chdir = /home/{site_user}/htdocs/{site_name}/
module = core.wsgi:application

# Virtual environment path
virtualenv = /home/{site_user}/vEnv

# Run as specific user and group
uid = {site_user}
gid = {site_user}

# Enable master process
master = true

# Set uWSGI protocol and socket
protocol = uwsgi
socket = 127.0.0.1:{app_socket}
chmod-socket = 660
vacuum = true  # Cleanup on shutdown

# Optimize worker processes
workers = 4  # Adjust based on CPU cores
cheaper = 2  # Start with 2 workers, scale as needed
cheaper-initial = 2
cheaper-overload = 2  # Spawn extra workers when overloaded
cheaper-step = 1

# Enable threads for concurrency
enable-threads = true
threads = 4

# Increase buffer size for handling large headers (OAuth/OpenID)
buffer-size = 16384

# Limit memory usage per worker (MB)
reload-on-rss = 300  # Restart worker if memory exceeds limit

# Enable harakiri (force-kill long-running requests)
harakiri = 60
harakiri-verbose = true

# Graceful shutdown on termination
die-on-term = true

# Enable logging
logto = /var/log/uwsgi/{site_name}.log
log-maxsize = 10485760  # 10MB max log size
log-backupname = /var/log/uwsgi/{site_name}.log.old

# Optimize file descriptor handling
close-on-exec = true
lazy-apps = true  # Load apps only in workers, reduces startup time

# Avoid errors from client disconnections
ignore-sigpipe = true
ignore-write-errors = true
disable-write-exception = true</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Set Permissions & Restart uWSGI</h4>
                    <div class="code-block">
                        <pre>sudo chown -R {site_user}:{site_user} /home/{site_user}/htdocs/{site_name} && sudo chmod -R 755 /home/{site_user}/htdocs/{site_name}
sudo systemctl start uwsgi && sudo systemctl enable uwsgi && sudo systemctl status uwsgi</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-6 mb-2">Update VHOST in Server Management</h4>
                    <p class="text-gray-300 mb-2">Add this configuration:</p>
                    <div class="code-block">
                        <pre>server {{
  listen 80;
  listen [::]:80;
  listen 443 ssl http2;
  listen [::]:443 ssl http2;
  {{{{ssl_certificate_key}}}}
  {{{{ssl_certificate}}}}
  server_name {site_name} www.{site_name};
  {{{{root}}}}

  {{{{nginx_access_log}}}}
  {{{{nginx_error_log}}}}

  if ($scheme != "https") {{
    rewrite ^ https://$host$uri permanent;
  }}

  location ~ /.well-known {{
    auth_basic off;
    allow all;
  }}

  {{{{settings}}}}

  index index.html;

  location / {{
    include uwsgi_params;
    uwsgi_read_timeout 3600;
    #uwsgi_pass unix:///run/uwsgi/app/weblate/socket;
    uwsgi_pass 127.0.0.1:{app_socket};
  }}

  if (-f $request_filename) {{
    break;
  }}
}}</pre>
                    </div>
                    
                    <!--<h4 class="text-lg font-semibold text-primary mt-4 mb-2">Enable Site Configuration</h4>
                    <div class="code-block">
                        <pre>sudo ln -s /etc/nginx/sites-available/{site_name} /etc/nginx/sites-enabled</pre>
                    </div>-->
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Restart uWSGI Service</h4>
                    <div class="code-block">
                        <pre>sudo systemctl restart uwsgi && sudo netstat -plnt | grep {app_socket}</pre>
                    </div>
                </div>
                
                <div id="gunicorn" class="tab-content hidden">
                    <h3 class="text-xl font-semibold text-primary mb-4">Gunicorn Configuration</h3>
                    <p class="text-gray-300 mb-4">First, test if Gunicorn is working:</p>
                    <div class="code-block">
                        <pre>pip3 install gunicorn
gunicorn --bind 0.0.0.0:8000 core.wsgi</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Create Socket File</h4>
                    <div class="code-block">
                        <pre>sudo nano /etc/systemd/system/{site_name}.socket</pre>
                    </div>
                    <p class="text-gray-300 mb-2">Add this configuration:</p>
                    <div class="code-block">
                        <pre>[Unit]
Description=gunicorn socket for {site_name}

[Socket]
ListenStream=/run/{site_name}.sock

[Install]
WantedBy=sockets.target</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Create Service File</h4>
                    <div class="code-block">
                        <pre>sudo nano /etc/systemd/system/{site_name}.service</pre>
                    </div>
                    <p class="text-gray-300 mb-2">Add this configuration:</p>
                    <div class="code-block">
                        <pre>[Unit]
Description=gunicorn daemon for {site_name}
Requires={site_name}.socket
After=network.target

[Service]
User={site_user}
Group=www-data
WorkingDirectory=/home/{site_user}/htdocs/{site_name}
ExecStart=/home/{site_user}/vEnv/bin/gunicorn \\
          --access-logfile - \\
          --workers 3 \\
          --bind unix:/run/{site_name}.sock \\
          core.wsgi:application

[Install]
WantedBy=multi-user.target</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Start and Enable Socket</h4>
                    <div class="code-block">
                        <pre>sudo systemctl start {site_name}.socket && sudo systemctl enable {site_name}.socket && sudo systemctl status {site_name}.socket</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-6 mb-2">Replace VHOST in Server Management</h4>
                    <!--<h4 class="text-lg font-semibold text-primary mt-6 mb-2">Nginx Configuration for Gunicorn</h4>
                    <div class="code-block">
                        <pre>sudo nano /etc/nginx/sites-available/{site_name}</pre>
                    </div>-->
                    <p class="text-gray-300 mb-2">Add this configuration:</p>
                    <div class="code-block">
                        <pre>server {{
  listen 80;
  listen [::]:80;
  listen 443 ssl http2;
  listen [::]:443 ssl http2;
  {{{{ssl_certificate_key}}}}
  {{{{ssl_certificate}}}}
  server_name {site_name} www.{site_name};
  {{{{root}}}}

  {{{{nginx_access_log}}}}
  {{{{nginx_error_log}}}}

  if ($scheme != "https") {{
    rewrite ^ https://$host$uri permanent;
  }}

  location ~ /.well-known {{
    auth_basic off;
    allow all;
  }}

  {{{{settings}}}}

  index index.html;

  location / {{
    include proxy_params;
    proxy_pass http://unix:/run/{site_name}.sock;
  }}

  if (-f $request_filename) {{
    break;
  }}
}}</pre>
                    </div>
                    
                    <h4 class="text-lg font-semibold text-primary mt-4 mb-2">Restart Services</h4>
                    <div class="code-block">
                    <pre>sudo systemctl daemon-reload && sudo systemctl restart {site_name}.socket && sudo systemctl restart nginx</pre>
                    </div>
                </div>
            </div>
        </section>
        
        <section id="testing" class="mb-16">
            <div class="flex items-center mb-6">
                <div class="bg-danger p-3 rounded-full mr-4">
                    <i class="fas fa-vial text-white text-xl"></i>
                </div>
                <h2 class="text-3xl font-bold text-white">Testing & Finalization</h2>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-danger mb-2">Allow Test Port</h3>
                <div class="code-block">
                    <pre>sudo ufw allow 8000</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-danger mb-2">Static Files & Database</h3>
                <div class="code-block">
                    <pre>python3 manage.py collectstatic
python3 manage.py makemigrations && python3 manage.py migrate
python3 manage.py runserver 0.0.0.0:8000</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-danger mb-2">Firewall Configuration</h3>
                <div class="code-block">
                    <pre>sudo ufw delete allow 8000 && sudo ufw allow "Nginx Full"</pre>
                </div>
            </div>
            
            <div class="step-item">
                <h3 class="text-xl font-semibold text-danger mb-2">Restart Services</h3>
                <div class="code-block">
                    <pre>sudo systemctl daemon-reload && sudo systemctl restart {site_name}.socket && sudo systemctl restart nginx</pre>
                </div>
            </div>
        </section>
        
        <section class="mb-16">
            <div class="flex items-center mb-6">
                <div class="bg-primary p-3 rounded-full mr-4">
                    <i class="fas fa-sync-alt text-white text-xl"></i>
                </div>
            <h2 class="text-3xl font-bold text-white">Future Updates</h2>
            </div>
            
            <div class="bg-slate-700/50 p-6 rounded-lg">
                <h3 class="text-xl font-semibold text-primary mb-4">One-Command Update Script</h3>
                <p class="text-gray-300 mb-4">For subsequent updates, run the following command:</p>
                <b>For uWSGI:</b>
                <div class="code-block">
                    <pre>cd ~ && source vEnv/bin/activate && cd htdocs/ && rm -rf {site_name}.bak && mv {site_name} {site_name}.bak && git clone https://{github_access_token}@github.com/{github_username}/{site_name}.git && cd {site_name} && python3 manage.py makemigrations && python3 manage.py migrate && python3 manage.py collectstatic && sudo systemctl restart uwsgi</pre>
                </div>
                <b>For Gunicorn:</b>
                <div class="code-block">
                    <pre>cd ~ && source vEnv/bin/activate && cd htdocs/ && rm -rf {site_name}.bak && mv {site_name} {site_name}.bak && git clone https://{github_access_token}@github.com/{github_username}/{site_name}.git && cd {site_name} && python3 manage.py makemigrations && python3 manage.py migrate && python3 manage.py collectstatic && sudo systemctl restart nginx {site_name}</pre>
                </div>
            </div>
        </section>
        
        <section class="mb-10">
            <div class="bg-slate-700/30 p-6 rounded-lg">
                <h2 class="text-2xl font-bold text-white mb-4">Helpful Resources</h2>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <a href="https://www.cloudpanel.io/docs/v2/python/deployment/uwsgi/" target="_blank" class="bg-slate-800/50 p-4 rounded-lg hover:bg-slate-800 transition flex items-center">
                        <i class="fas fa-external-link-alt text-primary mr-3"></i>
                        <div>
                            <h3 class="font-semibold text-white">uWSGI Deployment Guide</h3>
                            <p class="text-gray-400 text-sm">CloudPanel Documentation</p>
                        </div>
                    </a>
                    <a href="https://www.digitalocean.com/community/tutorials/how-to-set-up-django-with-postgres-nginx-and-gunicorn-on-ubuntu" target="_blank" class="bg-slate-800/50 p-4 rounded-lg hover:bg-slate-800 transition flex items-center">
                        <i class="fas fa-external-link-alt text-primary mr-3"></i>
                        <div>
                            <h3 class="font-semibold text-white">Gunicorn Deployment Guide</h3>
                            <p class="text-gray-400 text-sm">DigitalOcean Tutorial</p>
                        </div>
                    </a>
                    <a href="https://docs.djangoproject.com/en/stable/howto/deployment/" target="_blank" class="bg-slate-800/50 p-4 rounded-lg hover:bg-slate-800 transition flex items-center">
                        <i class="fas fa-external-link-alt text-primary mr-3"></i>
                        <div>
                            <h3 class="font-semibold text-white">Django Deployment Checklist</h3>
                            <p class="text-gray-400 text-sm">Official Django Documentation</p>
                        </div>
                    </a>
                    <a href="https://docs.nginx.com/nginx/admin-guide/web-server/app-gateway-uwsgi-django/" target="_blank" class="bg-slate-800/50 p-4 rounded-lg hover:bg-slate-800 transition flex items-center">
                        <i class="fas fa-external-link-alt text-primary mr-3"></i>
                        <div>
                            <h3 class="font-semibold text-white">Nginx with Django</h3>
                            <p class="text-gray-400 text-sm">Nginx Official Documentation</p>
                        </div>
                    </a>
                </div>
            </div>
        </section>
    </main>
    
    <footer class="bg-dark py-8 px-6">
        <div class="container mx-auto">
            <div class="flex flex-col md:flex-row justify-between items-center">
                <div class="mb-4 md:mb-0">
                    <p class="text-gray-400">Generated for <span class="text-white font-semibold">{site_name}</span></p>
                    <p class="text-gray-500 text-sm">© {2025} Django Deployment Guide Generator</p>
                </div>
                <div class="flex items-center space-x-4">
                    <a href="https://github.com/george-oyosa" target="_blank" class="text-gray-400 hover:text-white transition">
                        <i class="fab fa-github text-xl"></i>
                    </a>
                    <a href="https://www.djangoproject.com/" target="_blank" class="text-gray-400 hover:text-white transition">
                        <i class="fab fa-python text-xl"></i>
                    </a>
                </div>
            </div>
        </div>
    </footer>
    
    <script>
        // Tab switching functionality
        function showTab(tabId) {{
            // Hide all tab contents
            document.querySelectorAll('.tab-content').forEach(content => {{
                content.classList.add('hidden');
            }});
            
            // Remove active class from all tab buttons
            document.querySelectorAll('.tab-btn').forEach(btn => {{
                btn.classList.remove('active', 'bg-primary');
                btn.classList.add('bg-slate-600');
            }});
            
            // Show the selected tab content
            document.getElementById(tabId).classList.remove('hidden');
            
            // Add active class to the clicked button
            event.currentTarget.classList.remove('bg-slate-600');
            event.currentTarget.classList.add('active', 'bg-primary');
        }}
        
        // Dark/Light mode toggle functionality (just for UI, actual implementation would be more complex)
        const darkModeToggle = document.getElementById('darkModeToggle');
        darkModeToggle.addEventListener('click', () => {{
            const icon = darkModeToggle.querySelector('i');
            if (icon.classList.contains('fa-moon')) {{
                icon.classList.remove('fa-moon');
                icon.classList.add('fa-sun');
                // Would implement actual light mode here
            }} else {{
                icon.classList.remove('fa-sun');
                icon.classList.add('fa-moon');
                // Would implement actual dark mode here
            }}
        }});
        
        // Add copy functionality to code blocks
        document.querySelectorAll('.code-block').forEach(block => {{
            const codeText = block.querySelector('pre').innerText;
            const copyBtn = document.createElement('button');
            copyBtn.innerHTML = '<i class="fas fa-copy"></i>';
            copyBtn.className = 'absolute top-2 right-2 p-2 rounded-md bg-slate-700 hover:bg-slate-600 text-white transition';
            copyBtn.addEventListener('click', () => {{
                navigator.clipboard.writeText(codeText);
                copyBtn.innerHTML = '<i class="fas fa-check"></i>';
                setTimeout(() => {{
                    copyBtn.innerHTML = '<i class="fas fa-copy"></i>';
                }}, 2000);
            }});
            
            // Make the code block position relative for absolute positioning of the button
            block.style.position = 'relative';
            block.appendChild(copyBtn);
        }});
    </script>
</body>
</html>
"""

# Generate the text file with the deployment steps
black("\nEnsure you have set up appropriate DNS records for the domain/site-name pointing back to the VPS")

white("\nStart by updating the server...")

limegreen("\tsudo apt update")
limegreen("\tsudo apt install python3-venv python3-dev libpq-dev postgresql postgresql-contrib nginx curl")

white("\nNext, clone the repository...")

white("\nCreate PostgreSQL database...Ignore if you are not using PostgreSQL")
limegreen("\n\texits")
limegreen("\n\tsudo -u postgres psql")
limegreen(f"\tCREATE DATABASE {database_name};")
limegreen(f"\tALTER DATABASE {database_name} OWNER TO {database_user};")
limegreen(f"\t\\q")

black("\nMake the following change - add the user for the database with the appropriate authentication method (confirm the postgresql version, 14 in this case):")

limegreen("\tsudo nano /etc/postgresql/14/main/pg_hba.conf")

blue(f"local   {database_name}    {database_name}                                  md5")

limegreen("\tsudo systemctl restart postgresql")

black("\nTry connecting to the database with the new credentials...")
limegreen(f"\tpsql -d {database_name} -U {database_user}")
limegreen("\t\\q")

black("\nOptional to restore existing .sql backup file...")
limegreen(f"\tpsql -U {database_user} -W -d {database_name} -f (backup.sql file)")
white("End of PostgreSQL Configuration")

limegreen(f"\n\tusermod -aG sudo {site_user}")
limegreen(f"\tsu - {site_user}")
limegreen("\tcd htdocs")
limegreen(f"\tgit clone https://{github_access_token}@github.com/{github_username}/{site_name}.git")

white("\nvEnv setup...")
limegreen("\tcd")
limegreen("\tpython3 -m venv vEnv")
limegreen("\tsource vEnv/bin/activate")
limegreen(f"\tcd htdocs/{site_name}")
limegreen("\tpip3 install -r requirements.txt")

white("\nOPTION 1: Creating uWSGI configuration...")
limegreen(f"\tsudo nano /etc/uwsgi/apps-enabled/{site_name}.ini")
blue(f"""
[uwsgi]
# Load Python 3 plugin
plugins = python3

# Set working directory and WSGI application module
chdir = /home/{site_user}/htdocs/{site_name}/
module = core.wsgi:application

# Virtual environment path
virtualenv = /home/{site_user}/vEnv

# Run as specific user and group
uid = {site_user}
gid = {site_user}

# Enable master process
master = true

# Set uWSGI protocol and socket
protocol = uwsgi
socket = 127.0.0.1:{app_socket}
chmod-socket = 660
vacuum = true  # Cleanup on shutdown

# Optimize worker processes
workers = 4  # Adjust based on CPU cores
cheaper = 2  # Start with 2 workers, scale as needed
cheaper-initial = 2
cheaper-overload = 2  # Spawn extra workers when overloaded
cheaper-step = 1

# Enable threads for concurrency
enable-threads = true
threads = 4

# Increase buffer size for handling large headers (OAuth/OpenID)
buffer-size = 16384

# Limit memory usage per worker (MB)
reload-on-rss = 300  # Restart worker if memory exceeds limit

# Enable harakiri (force-kill long-running requests)
harakiri = 60
harakiri-verbose = true

# Graceful shutdown on termination
die-on-term = true

# Enable logging
logto = /var/log/uwsgi/{site_name}.log
log-maxsize = 10485760  # 10MB max log size
log-backupname = /var/log/uwsgi/{site_name}.log.old

# Optimize file descriptor handling
close-on-exec = true
lazy-apps = true  # Load apps only in workers, reduces startup time

# Avoid errors from client disconnections
ignore-sigpipe = true
ignore-write-errors = true
disable-write-exception = true

# Enable stats server (optional for monitoring)
#stats = 127.0.0.1:1717
#stats-http = true
""")

white("\nGrant necessary permissions...")
limegreen(f"\tsudo chown -R {site_user}:{site_user} /home/{site_user}/htdocs/{site_name} && sudo chmod -R 755 /home/{site_user}/htdocs/{site_name}")

white("\nRestart uWSGI and enable it to start on boot...")
limegreen(f"\tsudo systemctl start uwsgi && sudo systemctl enable uwsgi && sudo systemctl status uwsgi")

white("\nCreate Nginx configuration for uWSGI...")
limegreen(f"\tsudo nano /etc/nginx/sites-available/{site_name}")
blue(f"""
server {{
  listen 80;
  listen [::]:80;
  listen 443 ssl http2;
  listen [::]:443 ssl http2;
  {{{{ssl_certificate_key}}}}
  {{{{ssl_certificate}}}}
  server_name {site_name} www.{site_name};
  {{{{root}}}}

  {{{{nginx_access_log}}}}
  {{{{nginx_error_log}}}}

  if ($scheme != "https") {{
    rewrite ^ https://$host$uri permanent;
  }}

  location ~ /.well-known {{
    auth_basic off;
    allow all;
  }}

  {{{{settings}}}}

  index index.html;

  location / {{
    include uwsgi_params;
    uwsgi_read_timeout 3600;
    #uwsgi_pass unix:///run/uwsgi/app/weblate/socket;
    uwsgi_pass 127.0.0.1:{app_socket};
  }}

  if (-f $request_filename) {{
    break;
  }}
}}
""")

limegreen(f"\tsudo ln -s /etc/nginx/sites-available/{site_name} /etc/nginx/sites-enabled")

white("\nOPTION 2: Creating Gunicorn configuration...")
black("Testing if gunicorn is working fine... Install first")
limegreen("\n\tpip3 install gunicorn")
limegreen("\tgunicorn --bind 0.0.0.0:8000 core.wsgi")

limegreen(f"\tsudo nano /etc/systemd/system/{site_name}.socket")

blue(f"""
[Unit]
Description=gunicorn socket for {site_name}

[Socket]
ListenStream=/run/{site_name}.sock

[Install]
WantedBy=sockets.target
""")

white("\nCreating systemd service for Gunicorn...")
limegreen(f"\tsudo nano /etc/systemd/system/{site_name}.service")

blue(f"""
[Unit]
Description=gunicorn daemon for {site_name}
Requires={site_name}.socket
After=network.target

[Service]
User={site_user}
Group=www-data
WorkingDirectory=/home/{site_user}/htdocs/{site_name}
ExecStart=/home/{site_user}/vEnv/bin/gunicorn \\
          --access-logfile - \\
          --workers 3 \\
          --bind unix:/run/{site_name}.sock \\
          core.wsgi:application

[Install]
WantedBy=multi-user.target
""")

limegreen(f"\tsudo systemctl start {site_name}.socket && sudo systemctl enable {site_name}.socket && sudo systemctl status {site_name}.socket")

white("\nCreate Nginx configuration for Gunicorn...")
limegreen(f"\tsudo nano /etc/nginx/sites-available/{site_name}")
blue(f"""
server {{
  listen 80;
  listen [::]:80;
  listen 443 ssl http2;
  listen [::]:443 ssl http2;
  {{{{ssl_certificate_key}}}}
  {{{{ssl_certificate}}}}
  server_name {site_name} www.{site_name};
  {{{{root}}}}

  {{{{nginx_access_log}}}}
  {{{{nginx_error_log}}}}

  if ($scheme != "https") {{
    rewrite ^ https://$host$uri permanent;
  }}

  location ~ /.well-known {{
    auth_basic off;
    allow all;
  }}

  {{{{settings}}}}

  index index.html;

  location / {{
    include proxy_params;
    proxy_pass http://unix:/run/{site_name}.sock;
  }}

  if (-f $request_filename) {{
    break;
  }}
}}
""")

limegreen(f"\tsudo ln -s /etc/nginx/sites-available/{site_name} /etc/nginx/sites-enabled")

white("\nTesting...")
black("Allow port 8000 temporarily for testing...")
limegreen("\tsudo ufw allow 8000")

black("If DEBUG=False, run the next line - Recommended...")
limegreen("\tpython3 manage.py collectstatic (if DEBUG=False)")
limegreen("\n\tpython3 manage.py makemigrations && python3 manage.py migrate")
limegreen("\n\tpython3 manage.py runserver 0.0.0.0:8000")

white("\nFirewall configuration...")

limegreen(f'\tsudo ufw delete allow 8000 && sudo ufw allow "Nginx Full"')

white("\nReload and restart everything...")

limegreen(f"\tsudo systemctl daemon-reload && sudo systemctl restart {site_name}.socket && sudo systemctl restart nginx")

white("\nFor subsequent updates, run the following commands...")

limegreen(f"\tcd ~ && source vEnv/bin/activate && cd htdocs/ && rm -rf {site_name}.bak && mv {site_name} {site_name}.bak && git clone https://{github_access_token}@github.com/{github_username}/{site_name}.git && cd {site_name} && python3 manage.py makemigrations && python3 manage.py migrate && python3 manage.py collectstatic && sudo systemctl restart nginx {site_name}")

black("\nHere are some helpful links incase you get stuck: \n1. uWSGI: https://www.cloudpanel.io/docs/v2/python/deployment/uwsgi/ \n2. Gunicorn: https://www.digitalocean.com/community/tutorials/how-to-set-up-django-with-postgres-nginx-and-gunicorn-on-ubuntu")

# Write the HTML content to a file
with open(html_output, 'w') as f:
    f.write(html_content)

print(f"\n\033[92mDeployment guide generated successfully!\033[0m")
print(f"\033[97mText guide: {output_file}\033[0m")
print(f"\033[97mHTML guide: {html_output}\033[0m")