import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# Load dataset
data = pd.read_csv("dataset/creditcard.csv")

# 1. Dataset shape
print("Dataset Shape:", data.shape)

# 2. Missing values
print("\nMissing Values:")
print(data.isnull().sum().sum())

# 3. Duplicate records
print("\nDuplicate Records:")
print(data.duplicated().sum())

# 4. Transaction distribution
print("\nTransaction Distribution:")
print(data["Class"].value_counts())

# 5. Fraud percentage
fraud_percentage = (data["Class"].mean()) * 100

print("\nFraud Percentage:", fraud_percentage)

# 6. Visualize genuine and fraudulent transactions
sns.countplot(x="Class", data=data)

plt.title("Genuine vs Fraudulent Transactions")
plt.xlabel("Transaction Class")
plt.ylabel("Number of Transactions")

plt.show()

# 7. Transaction amount distribution
plt.figure(figsize=(8, 5))

sns.histplot(data["Amount"], bins=50)

plt.title("Transaction Amount Distribution")
plt.xlabel("Transaction Amount")
plt.ylabel("Frequency")

plt.show()