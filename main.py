
import streamlit as st

st.set_page_config(
    page_title="Student Performance Portal",
    page_icon="🎓",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: #101312;
    color: #F5F5F5;
}

.block-container {
    padding-top: 3rem;
    max-width: 1100px;
}

.brand {
    text-align: center;
    color: #D4AF37;
    font-size: 14px;
    letter-spacing: 5px;
    font-weight: 600;
}

.heading {
    text-align: center;
    color: #FFFFFF;
    font-size: 38px;
    font-weight: 700;
    margin-top: 12px;
}

.subtitle {
    text-align: center;
    color: #9CA3AF;
    font-size: 15px;
    margin-bottom: 30px;
}

.login-card {
    background: #1A211E;
    border: 1px solid #34483C;
    border-radius: 18px;
    padding: 30px;
}

.stTextInput input {
    background: #252D29;
    color: white;
    border: 1px solid #405348;
    border-radius: 8px;
}

.stButton button,
.stFormSubmitButton button {
    background: #16866A;
    color: white;
    border: none;
    border-radius: 8px;
    height: 45px;
    font-weight: 600;
}

.stButton button:hover,
.stFormSubmitButton button:hover {
    background: #20A47F;
    color: white;
}

label {
    color: #E5E7EB !important;
}

.footer {
    text-align: center;
    color: #6B7280;
    font-size: 12px;
    margin-top: 35px;
}
</style>
""", unsafe_allow_html=True)

# Header
st.markdown(
    '<div class="brand">✦ ACADEMIC EXCELLENCE ✦</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="heading">STUDENT PERFORMANCE</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="subtitle">ANALYSIS & MANAGEMENT PORTAL</div>',
    unsafe_allow_html=True
)

# Login layout
left, right = st.columns([1.1, 1], gap="large")

with left:
    st.write("")
    st.write("")
    st.markdown("## Welcome to Your")
    st.markdown("## Academic Portal")

    st.markdown(
        "<p style='color:#A1A1AA; font-size:16px;'>"
        "A smart platform to monitor academic progress, "
        "manage student records and analyse performance."
        "</p>",
        unsafe_allow_html=True
    )

    st.write("")
    st.markdown(
        "<p style='color:#D4AF37;'>✦ Smart Analytics</p>"
        "<p style='color:#D4AF37;'>✦ Secure Access</p>"
        "<p style='color:#D4AF37;'>✦ Academic Insights</p>",
        unsafe_allow_html=True
    )

with right:
    with st.container(border=True):

        st.markdown("### Secure Login")
        st.caption("Access your account to continue")

        role = st.selectbox(
            "Login As",
            ["Student", "Staff", "Admin"]
        )

        with st.form("login_form"):

            if role == "Student":
                username = st.text_input(
                    "Register Number",
                    placeholder="Enter register number"
                )
            elif role == "Staff":
                username = st.text_input(
                    "Staff ID",
                    placeholder="Enter staff ID"
                )
            else:
                username = st.text_input(
                    "Admin ID",
                    placeholder="Enter admin ID"
                )

            password = st.text_input(
                "Password",
                type="password",
                placeholder="Enter password"
            )

            submitted = st.form_submit_button(
                "SIGN IN",
                use_container_width=True
            )

            if submitted:
                if username and password:
                    st.info(
                        "Authentication will be connected in the next stage."
                    )
                else:
                    st.warning("Please enter your login details.")

st.markdown(
    "<div class='footer'>"
    "© 2026 Student Performance Analysis | Secure Academic Portal"
    "</div>",
    unsafe_allow_html=True
)
