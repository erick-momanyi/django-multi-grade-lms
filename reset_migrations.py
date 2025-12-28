# reset_and_migrate.py
import os
import glob
import shutil
import sys
import subprocess

def run_command(command, description):
    """Run a shell command and display output"""
    print(f"\n{description}...")
    print(f"Running: {command}")
    print("-" * 60)
    
    try:
        result = subprocess.run(
            command,
            shell=True,
            check=True,
            text=True,
            capture_output=False
        )
        print(f"✓ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ {description} failed with error code {e.returncode}")
        return False

def reset_migrations():
    """Reset all migrations and database for a fresh start"""
    
    print("=" * 60)
    print("LEVCHARY - DATABASE & MIGRATIONS RESET")
    print("=" * 60)
    
    # Step 1: Delete database
    print("\n[1/4] Deleting database...")
    db_files = ['db.sqlite3', 'db.sqlite3-journal']
    for db_file in db_files:
        if os.path.exists(db_file):
            try:
                os.remove(db_file)
                print(f"✓ Removed: {db_file}")
            except Exception as e:
                print(f"✗ Error removing {db_file}: {e}")
        else:
            print(f"- {db_file} not found (skipping)")
    
    # Step 2: Delete migration files
    print("\n[2/4] Deleting migration files...")
    migration_patterns = [
        'apps/**/migrations/*.py',
        'apps/**/migrations/*.pyc',
        'apps/**/migrations/__pycache__'
    ]
    
    deleted_count = 0
    for pattern in migration_patterns:
        migrations = glob.glob(pattern, recursive=True)
        for path in migrations:
            name = os.path.basename(path)
            
            # Skip __init__.py
            if name == '__init__.py':
                continue
            
            try:
                if os.path.isdir(path):
                    # Remove directory (like __pycache__)
                    shutil.rmtree(path)
                    print(f"✓ Removed directory: {path}")
                else:
                    # Remove file
                    os.remove(path)
                    print(f"✓ Removed file: {path}")
                deleted_count += 1
            except Exception as e:
                print(f"✗ Error removing {path}: {e}")
    
    print(f"\nTotal items deleted: {deleted_count}")
    
    # Step 3: Verify __init__.py exists in all migration folders
    print("\n[3/4] Verifying migration folders...")
    apps = ['users', 'instructors', 'students', 'analytics']
    for app in apps:
        migration_dir = os.path.join('apps', app, 'migrations')
        init_file = os.path.join(migration_dir, '__init__.py')
        
        # Create migrations directory if it doesn't exist
        if not os.path.exists(migration_dir):
            os.makedirs(migration_dir)
            print(f"✓ Created: {migration_dir}")
        
        # Create __init__.py if it doesn't exist
        if not os.path.exists(init_file):
            with open(init_file, 'w') as f:
                f.write('')
            print(f"✓ Created: {init_file}")
        else:
            print(f"- {init_file} exists")
    
    print("\n[4/4] Reset completed!")
    return True

def run_migrations():
    """Run Django migrations"""
    print("\n" + "=" * 60)
    print("RUNNING MIGRATIONS")
    print("=" * 60)
    
    # Make migrations
    if not run_command("python manage.py makemigrations", "Creating migrations"):
        return False
    
    # Apply migrations
    if not run_command("python manage.py migrate", "Applying migrations"):
        return False
    
    return True

def populate_data():
    """Populate sample data"""
    print("\n" + "=" * 60)
    print("POPULATING SAMPLE DATA")
    print("=" * 60)
    
    return run_command("python manage.py populate_sample_data", "Populating data")

if __name__ == "__main__":
    try:
        # Confirm before proceeding
        print("\n⚠️  WARNING: This will delete your database and all migrations!")
        print("This action cannot be undone.\n")
        
        response = input("Are you sure you want to continue? (yes/no): ").strip().lower()
        
        if response not in ['yes', 'y']:
            print("\n✗ Reset cancelled by user.")
            sys.exit(1)
        
        # Ask if user wants to auto-run migrations
        auto_run = input("\nDo you want to automatically run migrations after reset? (yes/no): ").strip().lower()
        
        # Reset migrations
        if not reset_migrations():
            print("\n✗ Reset failed!")
            sys.exit(1)
        
        # Auto-run migrations if requested
        if auto_run in ['yes', 'y']:
            if not run_migrations():
                print("\n✗ Migrations failed!")
                sys.exit(1)
            
            # Ask about populating data
            populate = input("\nDo you want to populate sample data? (yes/no): ").strip().lower()
            if populate in ['yes', 'y']:
                if not populate_data():
                    print("\n✗ Data population failed!")
                    sys.exit(1)
        else:
            print("\n" + "=" * 60)
            print("NEXT STEPS")
            print("=" * 60)
            print("Run the following commands in order:")
            print()
            print("1. python manage.py makemigrations")
            print("2. python manage.py migrate")
            print("3. python manage.py populate_sample_data")
            print("=" * 60)
        
        print("\n✓ All operations completed successfully!")
        sys.exit(0)
            
    except KeyboardInterrupt:
        print("\n\n✗ Operation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
