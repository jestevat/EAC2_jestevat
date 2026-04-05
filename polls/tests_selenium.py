from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.contrib.auth.models import User
from django.utils import timezone
from polls.models import Question

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException


class MySeleniumTests(StaticLiveServerTestCase):

    @classmethod
    def setUpClass(cls):
        """Configuració inicial: Obrir Selenium amb Firefox i crear superusuari."""
        super().setUpClass()

        opts = Options()
        opts.add_argument("--headless")
        cls.selenium = webdriver.Firefox(options=opts)
        cls.selenium.implicitly_wait(5)

        # Crear superusuari per al test
        user = User.objects.create_user("isard", "isard@test.com", "pirineus")
        user.is_superuser = True
        user.is_staff = True
        user.save()

        # Crear una Question de prova
        Question.objects.create(
            question_text="Qui és el teu color preferit?",
            pub_date=timezone.now()
        )

    @classmethod
    def tearDownClass(cls):
        """Tancar Selenium després de les proves."""
        cls.selenium.quit()
        super().tearDownClass()

    def login(self, username, password):
        self.selenium.get(f"{self.live_server_url}/admin/login/")
        self.selenium.find_element(By.NAME, "username").clear()
        self.selenium.find_element(By.NAME, "username").send_keys(username)
        self.selenium.find_element(By.NAME, "password").clear()
        self.selenium.find_element(By.NAME, "password").send_keys(password)
        self.selenium.find_element(By.XPATH, '//input[@value="Log in"]').click()

    def test_staff_user_can_view_questions_but_not_add_or_delete(self):
        wait = WebDriverWait(self.selenium, 10)

        # 1. Login com a superadmin
        self.login("isard", "pirineus")
        self.assertIn("Site administration", self.selenium.page_source)

        # 2. Anar a la secció d'usuaris
        self.selenium.get(f"{self.live_server_url}/admin/auth/user/")

        # 3. Fer clic a "Add user"
        add_user_link = wait.until(
            EC.presence_of_element_located(
                (By.XPATH, '//a[contains(@href, "/admin/auth/user/add/")]')
            )
        )
        add_user_link.click()

        # 4. Crear el nou usuari
        wait.until(
            EC.presence_of_element_located((By.NAME, "username"))
        ).send_keys("staffuser")

        self.selenium.find_element(By.NAME, "password1").send_keys("1234test")
        self.selenium.find_element(By.NAME, "password2").send_keys("1234test")
        self.selenium.find_element(By.NAME, "_save").click()

        # 5. Marcar Staff status
        staff_checkbox = wait.until(
            EC.presence_of_element_located((By.ID, "id_is_staff"))
        )
        if not staff_checkbox.is_selected():
            staff_checkbox.click()

        # 6. Afegir NOMÉS el permís "Can view question"
        permissions_from = wait.until(
            EC.presence_of_element_located((By.ID, "id_user_permissions_from"))
        )
        permissions_to = wait.until(
            EC.presence_of_element_located((By.ID, "id_user_permissions_to"))
        )

        found = False
        option_value = None
        option_text = None

        for option in permissions_from.find_elements(By.TAG_NAME, "option"):
            if "Can view question" in option.text:
                option_value = option.get_attribute("value")
                option_text = option.text
                found = True
                break

        self.assertTrue(found, "No s'ha trobat el permís 'Can view question'")

        # Mou l'opció de la llista esquerra a la dreta amb JavaScript
        self.selenium.execute_script("""
            const fromSelect = arguments[0];
            const toSelect = arguments[1];
            const value = arguments[2];
            const text = arguments[3];

            let target = null;
            for (const opt of fromSelect.options) {
                if (opt.value === value) {
                    target = opt;
                    break;
                }
            }

            if (target) {
                const newOption = new Option(text, value, true, true);
                toSelect.add(newOption);
                target.remove();
            }
        """, permissions_from, permissions_to, option_value, option_text)

        # Assegurem que totes les opcions del select dret quedin seleccionades en enviar el formulari
        self.selenium.execute_script("""
            const toSelect = arguments[0];
            for (const opt of toSelect.options) {
                opt.selected = true;
            }
        """, permissions_to)

        # 7. Guardar canvis de l'usuari
        self.selenium.find_element(By.NAME, "_save").click()

        # 8. Comprovar a la BD que existeix i és staff
        user = User.objects.filter(username="staffuser").first()
        self.assertIsNotNone(user)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)

       # 9. Tancar sessió del superusuari
       self.selenium.get(f"{self.live_server_url}/admin/logout/")

       # Si surt la pantalla de confirmació de logout, la confirmem
       try:
            self.selenium.find_element(By.XPATH, '//input[@value="Log out"]').click()
       except NoSuchElementException:
            pass

        # 10. Anar explícitament al login i entrar com a staff
        self.selenium.get(f"{self.live_server_url}/admin/login/")
        self.login("staffuser", "1234test")

       # 11. Comprovar que veu "Questions"
        self.assertIn("Questions", self.selenium.page_source)

        # 12. Entrar a la secció de Questions
        self.selenium.get(f"{self.live_server_url}/admin/polls/question/")
        self.assertIn("Select question to change", self.selenium.page_source)

        # 13. Comprovar que NO pot crear Questions
        self.assertNotIn("Add question", self.selenium.page_source)

        # 14. Entrar a una Question existent
        self.selenium.find_element(By.LINK_TEXT, "Qui és el teu color preferit?").click()

        # 15. Comprovar que NO pot esborrar
        self.assertNotIn("Delete", self.selenium.page_source)

        # 16. Comprovar que tampoc pot guardar canvis
        self.assertNotIn("Save", self.selenium.page_source)
        self.assertNotIn("Save and add another", self.selenium.page_source)
        self.assertNotIn("Save and continue editing", self.selenium.page_source)

        # 17. Comprovació extra: no ha d'existir cap enllaç Delete
        try:
            self.selenium.find_element(By.XPATH, '//a[contains(text(),"Delete")]')
            assert False, "Trobat enllaç Delete i no hi hauria de ser"
        except NoSuchElementException:
            pass
