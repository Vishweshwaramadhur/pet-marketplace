"""
create_admin.py
===============
Run this script ONCE after setting up the database to create
the first admin user.

Usage:
    python create_admin.py

Make sure your .env file is configured before running.
"""

import os
from getpass import getpass
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash
import mysql.connector

load_dotenv()

def main():
    print("\n=== PetBazaar – Create Admin User ===\n")

    username = input("Admin username: ").strip()
    if not username or len(username) < 3:
        print("Error: Username must be at least 3 characters.")
        return

    password = getpass("Admin password (min 6 chars): ")
    if len(password) < 6:
        print("Error: Password must be at least 6 characters.")
        return

    confirm = getpass("Confirm password: ")
    if password != confirm:
        print("Error: Passwords do not match.")
        return

    try:
        conn = mysql.connector.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            user=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'pet_marketplace'),
        )
        cur = conn.cursor()

        # Check if username already exists
        cur.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cur.fetchone():
            # If exists, promote to admin
            cur.execute(
                "UPDATE users SET role = 'admin' WHERE username = %s",
                (username,)
            )
            conn.commit()
            print(f"\n✅ User '{username}' has been promoted to admin.")
        else:
            pw_hash = generate_password_hash(password)
            cur.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, 'admin')",
                (username, pw_hash)
            )
            conn.commit()
            print(f"\n✅ Admin user '{username}' created successfully!")

        cur.close()
        conn.close()
        print("You can now log in at /login\n")

    except mysql.connector.Error as e:
        print(f"\n❌ Database error: {e}")
        print("Check your .env DB credentials and make sure database.sql has been imported.\n")


if __name__ == '__main__':
    main()
