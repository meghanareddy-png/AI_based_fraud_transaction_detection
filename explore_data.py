import pandas as pd

# Load the dataset
data = pd.read_csv("dataset/creditcard.csv")

# Display first 5 transactions
print("FIRST FIVE TRANSACTIONS:")
print(data.head())

# Dataset information
print("\nDATASET INFORMATION:")
data.info()

# Count genuine and fraudulent transactions
print("\nTRANSACTION COUNTS:")
print(data["Class"].value_counts())

# Check dataset shape
print("\nDATASET SHAPE:")
print(data.shape)