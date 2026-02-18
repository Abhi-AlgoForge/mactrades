var pwd = document.getElementById('pwd');
var eye = document.getElementById('eye');
var signInBtn = document.getElementById('signIn');
var overwriteBtn = document.getElementById('overwriteBtn');
var signOutBtn = document.getElementById('signOutBtn');
var loginContainer = document.getElementById('login-container');
var dashboardContainer = document.getElementById('dashboard-container');

eye.addEventListener('click',togglePass);

var lgUsrId = null;
var isMain = false;

function togglePass(){
   eye.classList.toggle('active');
   (pwd.type == 'password') ? pwd.type = 'text' : pwd.type = 'password';
}


signInBtn.addEventListener("click", function () {
    event.preventDefault();
    var email = document.form1.usrId.value;
    var password = document.form1.password.value;

    $.ajax({
        url: "/check_login",
        type: "POST",
        contentType: "application/json; charset=UTF-8",
        data: JSON.stringify({'usr_id': email, 'pwd': password}),
        dataType: 'json',
        success: function(response) {
            if (response.msg != "success") {
                alert(response.msg);

            }else{
                lgUsrId = response.usr_id;
                isMain = response.is_main;
                toggleContainers();
                get_stats();
            }
        }
    });

});


async function get_stats() {
    var tempID = null;
    if (isMain){
        tempID = 'config';
    } else {
        tempID = lgUsrId;
    }
    $.ajax({
        url: "/get_bot_stat",
        type: "POST",
        contentType: "application/json; charset=UTF-8",
        data: JSON.stringify({'usrID': tempID}),
        dataType: 'json',
        success: function(data) {

            document.getElementById('apiKey').value = data['api_key'];
            document.getElementById('apiSecret').value = data['api_sec'];
            document.getElementById('apiPassphrase').value = data['api_passphrase'];
            document.getElementById('stopLoss').value = data['stop_loss'];
            document.getElementById('marginMode').value = data['margin_mode'];
            document.getElementById('takeProfit').value = data['tp_mode'];
            document.getElementById('risk').value = data['risk'];
            document.getElementById('lev').value = data['lev'];
            document.getElementById('botStat').value = data['bot_stat'];
            document.getElementById('minBal').value = data['min_bal'];
            document.getElementById('tgID').value = data['tg_id'];
            document.getElementById('orderMode').value = data['order_mode'];
            document.getElementById('blacklistKeywords').value = data['blacklist_keywords'];
            document.getElementById('tp1').value = data['tp_per'][0];
            document.getElementById('tp2').value = data['tp_per'][1];
            document.getElementById('tp3').value = data['tp_per'][2];
            document.getElementById('tp4').value = data['tp_per'][3];

            document.getElementById('tp1_qty').value = data['tp_qty_per'][0];
            document.getElementById('tp2_qty').value = data['tp_qty_per'][1];
            document.getElementById('tp3_qty').value = data['tp_qty_per'][2];
            document.getElementById('tp4_qty').value = data['tp_qty_per'][3];

            if (isMain) {
                document.querySelectorAll("#userList li").forEach(li => li.remove());

                for (let i = 0; i < data['users'].length; i++) {
                    var usrId = data['users'][i]['userId'];
                    var pwd = data['users'][i]['password'];
                    addUser(usrId, pwd);
                }
            } else {
                document.getElementById("grp2").style.display = 'none';
                document.getElementById("myUsrId").style.display = 'none';
                document.getElementById("myPwd").style.display = 'none';
                document.getElementById("myUsrIdLabel").style.display = 'none';
                document.getElementById("myPwdLabel").style.display = 'none';
            }
        }
    });

}

signOutBtn.addEventListener("click", function () {
    loginContainer.style.display = 'block';
    dashboardContainer.style.display = 'none';
});


function toggleContainers() {
    loginContainer.style.display = 'none';
    dashboardContainer.style.display = 'block';
}

overwriteBtn.addEventListener("click", function () {
    event.preventDefault();
    var api_key = document.form2.apiKey.value;
    var api_sec = document.form2.apiSecret.value;
    var api_pass = document.form2.apiPassphrase.value;
    var sl = document.form2.stopLoss.value;
    var risk = document.form2.risk.value;
    var lev = document.form2.lev.value;
    var bot_stat = document.form2.botStat.value;
    var margin_mode = document.form2.marginMode.value;
    var tp_mode = document.form2.takeProfit.value;
    var min_bal = document.form2.minBal.value;
    var tg_id = document.form2.tgID.value;
    var my_usr_id = document.form2.myUsrId.value;
    var my_pwd = document.form2.myPwd.value;
    var order_mode = document.form2.orderMode.value;
    var black_list = document.form2.blacklistKeywords.value;

    var tp_per_list = [document.form2.tp1.value,
                        document.form2.tp2.value,
                        document.form2.tp3.value,
                        document.form2.tp4.value,]
    var tp_qty_per_list = [document.form2.tp1_qty.value,
                        document.form2.tp2_qty.value,
                        document.form2.tp3_qty.value,
                        document.form2.tp4_qty.value,]

    var userList = document.getElementById("userList").getElementsByClassName("listGroup");
    var usersData = [];
    for (var i = 0; i < userList.length; i++) {
        var userId = userList[i].querySelector("[name='userListUserID']").value;
        var password = userList[i].querySelector("[name='userListPassword']").value;
        usersData.push({userId: userId, password: password});
    }
    var updates = {
                'api_key': api_key,
                'api_sec': api_sec,
                'api_passphrase': api_pass,
                'stop_loss': sl,
                'risk': risk,
                'tp_mode': tp_mode,
                'tg_id': tg_id,
                'margin_mode': margin_mode,
                'lev': lev,
                'min_bal': min_bal,
                'order_mode': order_mode,
                'blacklist_keywords': black_list,
                'tp_per': tp_per_list,
                'tp_qty_per': tp_qty_per_list,
                'bot_stat': bot_stat}
    if (isMain) {
        updates['users'] = usersData;
        updates['my_usr_id'] = my_usr_id;
        updates['my_pwd'] = my_pwd;
    }

    var data_param = {"updated": updates, 'userID': lgUsrId, 'is_main': isMain}
    $.ajax({
        url: "/set_bot_stat",
        type: "POST",
        contentType: "application/json; charset=UTF-8",
        data: JSON.stringify(data_param),
        dataType: 'json',
        success: function(response) {
            alert("Data Updated");
        }
    });
    setTimeout(function() {get_stats();}, 3000);
});

function addUser(usrId, pwd) {
    var listItem = document.createElement("li");
    var userIdInput = document.createElement("input");

    userIdInput.type = "text";
    userIdInput.name = "userListUserID";
    userIdInput.value = usrId;
    userIdInput.className = "listInput";

    var passwordInput = document.createElement("input");
    passwordInput.type = "password";
    passwordInput.name = "userListPassword";
    passwordInput.value = pwd;
    passwordInput.className = "listInput";

    var deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.innerHTML = "Delete";
    deleteButton.className = "delBtn";
    deleteButton.onclick = function () {
        document.getElementById("userList").removeChild(listItem);
    };

    var listGroup = document.createElement("div");
    listGroup.className = "listGroup";

    listGroup.appendChild(userIdInput);
    listGroup.appendChild(passwordInput);
    listGroup.appendChild(deleteButton);
    listItem.appendChild(listGroup);

    document.getElementById("userList").appendChild(listItem);
}

