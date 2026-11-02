from playwright.sync_api import Playwright , sync_playwright

def get_token(playwright:Playwright,email:str,password:str,pin:str,):
    api_context=playwright.request.new_context(base_url="https://staging-backend.realbricks.com")
    response=api_context.post("/api/v1/login?loginType=Web",
            data={"email":email,"password":password},
            headers={"content-type":"application/json; charset=utf-8",
                    })
    
with sync_playwright() as playwright:
    get_token(playwright,"sagar1595@yopmail.com","U2FsdGVkX195Yu9XqVZHgRsajoUTXiOKx1wawLP0SVE","0000")
    