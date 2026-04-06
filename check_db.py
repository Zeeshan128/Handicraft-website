import sqlite3

conn = sqlite3.connect("instance/database.db")
cursor = conn.cursor()

print("📦 Tables in Database:")
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
print(tables)

print("\n📋 Orders:")
cursor.execute("SELECT * FROM 'order';")
orders = cursor.fetchall()
print(orders)

print("\n🛍 Order Items:")
cursor.execute("SELECT * FROM order_item;")
items = cursor.fetchall()
print(items)

conn.close()
