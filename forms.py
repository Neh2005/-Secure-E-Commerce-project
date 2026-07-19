# forms.py
# It consists of all web forms like login, sign up etc used in the application
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, TextAreaField, DecimalField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Email, Length

#User registration
class RegisterForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=8)])
    submit = SubmitField('Create account')   

# User login
class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=254)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    remember = BooleanField("Remember Me")
    submit = SubmitField("Sign in")          

# Form to create new product
class ProductForm(FlaskForm):
    title = StringField('Title', validators=[DataRequired()])
    description = TextAreaField('Description', validators=[DataRequired()])
    price = DecimalField('Price', validators=[DataRequired()])
    is_digital = BooleanField('Digital product')
    submit = SubmitField('Create')

# To allow users to update their display name. Length limits protect against abuse and database overflow.
class ProfileForm(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    submit = SubmitField("Save Changes")