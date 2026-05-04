from django.shortcuts import render, redirect
from django.db.models import Sum
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm

from .models import Transaction
from .forms import TransactionForm, RegisterForm

# PDF imports
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet

import json


# ================= AUTH VIEWS =================

def register_view(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')
    else:
        form = RegisterForm()

    return render(request, 'register.html', {'form': form})


def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('dashboard')
    else:
        form = AuthenticationForm()

    return render(request, 'login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')


# ================= MAIN APP VIEWS =================

from datetime import datetime

@login_required
def dashboard(request):
    transactions = Transaction.objects.filter(user=request.user)

    # ✅ Month filter
    month = request.GET.get('month')
    if month:
        transactions = transactions.filter(date__month=month)

    # totals
    income = transactions.filter(type='income').aggregate(Sum('amount'))['amount__sum'] or 0
    expense = transactions.filter(type='expense').aggregate(Sum('amount'))['amount__sum'] or 0
    balance = income - expense

    # ✅ recent transactions
    recent_transactions = transactions.order_by('-id')[:5]

    # expense by category (pie chart)
    expense_data = (
        transactions.filter(type='expense')
        .values('category')
        .annotate(total=Sum('amount'))
    )

    categories = [item['category'] for item in expense_data]
    amounts = [float(item['total']) for item in expense_data]

    # bar chart
    chart_data = {
        'income': float(income or 0),
        'expense': float(expense or 0),
    }

    # month list
    months = [
        (1, "Jan"), (2, "Feb"), (3, "Mar"),
        (4, "Apr"), (5, "May"), (6, "Jun"),
        (7, "Jul"), (8, "Aug"), (9, "Sep"),
        (10, "Oct"), (11, "Nov"), (12, "Dec"),
    ]

    context = {
        'income': income,
        'expense': expense,
        'balance': balance,
        'transactions': transactions,
        'recent_transactions': recent_transactions,
        'chart_data': json.dumps(chart_data),
        'categories': json.dumps(categories),
        'amounts': json.dumps(amounts),
        'months': months,
        'selected_month': int(month) if month else None,
    }

    return render(request, 'dashboard.html', context)

@login_required
def add_transaction(request):
    if request.method == 'POST':
        form = TransactionForm(request.POST)
        if form.is_valid():
            transaction = form.save(commit=False)
            transaction.user = request.user
            transaction.save()
            return redirect('dashboard')
    else:
        form = TransactionForm()

    return render(request, 'add_transaction.html', {'form': form})


@login_required
def transaction_history(request):
    transactions = Transaction.objects.filter(user=request.user)

    # get filter from URL
    filter_type = request.GET.get('type')

    if filter_type == 'income':
        transactions = transactions.filter(type='income')
    elif filter_type == 'expense':
        transactions = transactions.filter(type='expense')

    transactions = transactions.order_by('-id')

    return render(request, 'history.html', {
        'transactions': transactions
    })


@login_required
def download_report(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="financial_report.pdf"'

    doc = SimpleDocTemplate(response, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()

    # Title
    elements.append(Paragraph("Financial Report", styles['Title']))
    elements.append(Spacer(1, 12))

    transactions = Transaction.objects.filter(user=request.user)

    income = sum(t.amount for t in transactions if t.type == 'income')
    expense = sum(t.amount for t in transactions if t.type == 'expense')
    balance = income - expense

    # Summary
    elements.append(Paragraph(f"Total Income: ₹{income}", styles['Normal']))
    elements.append(Paragraph(f"Total Expense: ₹{expense}", styles['Normal']))
    elements.append(Paragraph(f"Balance: ₹{balance}", styles['Normal']))
    elements.append(Spacer(1, 12))

    # Table
    data = [['Date', 'Type', 'Category', 'Description', 'Amount']]
    for t in transactions:
        desc = (t.description[:30] + '...') if t.description and len(t.description) > 30 else (t.description or '-')

        data.append([
            str(t.date),
            t.type,
            str(t.category),
            desc,
            str(t.amount)
        ])

    table = Table(data, colWidths=[80, 60, 100, 150, 80])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))

    elements.append(table)

    doc.build(elements)
    return response

from django.shortcuts import get_object_or_404

@login_required
def edit_transaction(request, id):
    transaction = get_object_or_404(Transaction, id=id, user=request.user)

    if request.method == 'POST':
        form = TransactionForm(request.POST, instance=transaction)
        if form.is_valid():
            form.save()
            return redirect('history')
    else:
        form = TransactionForm(instance=transaction)

    return render(request, 'edit_transaction.html', {'form': form})


@login_required
def delete_transaction(request, id):
    transaction = get_object_or_404(Transaction, id=id, user=request.user)

    if request.method == 'POST':
        transaction.delete()
        return redirect('history')

    return render(request, 'delete_confirm.html', {'transaction': transaction})


import math

@login_required
def loan_calculator(request):
    result = None

    if request.method == 'POST':
        principal = float(request.POST.get('amount'))
        rate = float(request.POST.get('rate')) / 100 / 12
        time = int(request.POST.get('time'))

        # EMI Formula
        emi = (principal * rate * (1 + rate)**time) / ((1 + rate)**time - 1)

        total_payment = emi * time
        total_interest = total_payment - principal

        result = {
            'emi': round(emi, 2),
            'total_payment': round(total_payment, 2),
            'total_interest': round(total_interest, 2),
        }

    return render(request, 'loan_calculator.html', {'result': result})