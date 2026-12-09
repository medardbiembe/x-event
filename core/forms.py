from django import forms
from django.contrib.auth import get_user_model

User = get_user_model()


class OrganizerRegisterForm(forms.Form):
    """Formulaire d'inscription pour un organisateur."""
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "Nom d'utilisateur",
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "email@example.com",
        }),
    )
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "Mot de passe (8+ caractères)",
        }),
    )
    password_confirm = forms.CharField(
        widget=forms.PasswordInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "Confirmer le mot de passe",
        }),
    )
    organization_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "Nom de votre organisation",
        }),
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "Téléphone (optionnel)",
        }),
    )

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Ce nom d'utilisateur est déjà pris.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"]
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Un compte existe déjà avec cet email.")
        return email

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("password")
        pwd2 = cleaned.get("password_confirm")
        if pwd and pwd2 and pwd != pwd2:
            raise forms.ValidationError("Les mots de passe ne correspondent pas.")
        return cleaned


class ControllerInviteForm(forms.Form):
    """Formulaire d'invitation d'un contrôleur."""
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "w-full rounded-md border-gray-300 px-3 py-2 text-sm",
            "placeholder": "email@example.com",
        }),
    )